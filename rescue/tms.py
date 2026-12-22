"""Documented TMS adapter. All mutations require a persisted idempotency key."""
import hashlib
import json
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime

from .db import encode

TMS_ORIGIN = "https://d2fx6o52qv8n2b.cloudfront.net"


class TmsError(Exception):
    def __init__(self, code, retryable=False):
        super().__init__(code)
        self.code, self.retryable = code, retryable


def tenant_id(key):
    return hashlib.sha256(key.encode()).hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Never forward credentials to a redirected host.


def http_transport(method, url, headers, payload, timeout):
    body = encode(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=timeout) as response:
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise TmsError("response_too_large")
            return response.status, dict(response.headers), json.loads(raw or b"{}")
    except urllib.error.HTTPError as error:
        # Provider bodies can contain customer PII. Never include them in errors/logs.
        return error.code, dict(error.headers), {}
    except (urllib.error.URLError, TimeoutError, OSError):
        raise TmsError("transport_unknown", True) from None
    except (ValueError, UnicodeError):
        raise TmsError("invalid_json", True) from None


class RateLimiter:
    """Database-backed pacing shared by polling, reads, writes and retries.

    2.1 seconds/request gives <30 requests in any rolling minute; no initial burst.
    Reservations are committed before sleeping so concurrent threads cannot burst.
    """
    def __init__(self, store, interval=2.1, sleep=time.sleep, clock=time.time):
        self.store, self.interval, self.sleep, self.clock = store, interval, sleep, clock

    def acquire(self, tenant):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT next_at FROM rate_slots WHERE tenant=?", (tenant,)).fetchone()
            now = self.clock()
            when = max(now, row[0] if row else now)
            db.execute("INSERT INTO rate_slots VALUES(?,?) ON CONFLICT(tenant) DO UPDATE SET next_at=excluded.next_at",
                       (tenant, when + self.interval))
        self.sleep(max(0, when - now))

    def defer(self, tenant, delay):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO rate_slots VALUES(?,?) ON CONFLICT(tenant) DO UPDATE SET next_at=MAX(next_at,excluded.next_at)",
                       (tenant, self.clock() + delay))


def retry_after(headers):
    raw = next((str(v) for k, v in headers.items() if k.lower() == "retry-after"), "1")
    try:
        return max(0, float(raw))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(raw).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError):
            return 1


class TmsClient:
    def __init__(self, key, limiter, base=TMS_ORIGIN, transport=http_transport,
                 sleep=time.sleep, attempts=4):
        # The evaluator supplies a key, never a URL. URLs are deployment configuration.
        if base.rstrip("/") != TMS_ORIGIN and transport is http_transport:
            raise ValueError("TMS origin must match the reviewed sandbox origin")
        self.key, self.tenant = key, tenant_id(key)
        self.limiter, self.base = limiter, base.rstrip("/")
        self.transport, self.sleep, self.attempts = transport, sleep, attempts

    def request(self, method, path, payload=None, operation_id=None):
        if method != "GET" and not operation_id:
            raise ValueError("A durable operation id is required for every write")
        headers = {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"}
        if operation_id:
            headers["Idempotency-Key"] = operation_id
        last = TmsError("unavailable", True)
        for attempt in range(self.attempts):
            self.limiter.acquire(self.tenant)
            try:
                status, response_headers, data = self.transport(method, self.base + path, headers, payload, 8)
                if 200 <= status < 300:
                    return data
                if status == 429:
                    delay = retry_after(response_headers)
                    self.limiter.defer(self.tenant, delay)
                    last = TmsError("rate_limited", True)
                    # Preserve long Retry-After without tying up a synchronous hook for minutes.
                    if delay > 15:
                        raise last
                elif status >= 500 or status in (408, 425):
                    last = TmsError("upstream_" + str(status), True)
                else:
                    raise TmsError("upstream_" + str(status), False)
            except TmsError as error:
                if not error.retryable or error.code == "rate_limited":
                    raise
                last = error
            if attempt + 1 < self.attempts:
                self.sleep(min(4, 0.3 * 2 ** attempt) + random.uniform(0, 0.2))
        raise last

    def shipment(self, awb):
        result = self.request("GET", "/v1/shipments/" + urllib.parse.quote(awb, safe=""))
        for key in ("shipment", "data"):
            if isinstance(result, dict) and isinstance(result.get(key), dict):
                result = result[key]
        return result

    def ndrs(self, awb=None, status="open"):
        page, seen = 1, set()
        while page is not None:
            if str(page) in seen or len(seen) >= 1000:
                raise TmsError("pagination_loop")
            seen.add(str(page))
            query = {"status": status, "page": page, "per_page": 50}
            if awb:
                query["awb"] = awb
            result = self.request("GET", "/v1/ndr?" + urllib.parse.urlencode(query))
            if not isinstance(result, dict):
                raise TmsError("ndr_schema_mismatch")
            items = next((result[k] for k in ("items", "events", "ndrs", "ndr_events", "data")
                          if isinstance(result.get(k), list)), None)
            if items is None:
                raise TmsError("ndr_schema_mismatch")
            for item in items:
                if not awb or str(item.get("awb")) == awb:
                    yield item
            if "next_page" not in result:
                raise TmsError("pagination_schema_mismatch")
            page = result["next_page"]

    def serviceable(self, pincode):
        result = self.request("GET", "/v1/pincodes/" + pincode)
        if isinstance(result.get("data"), dict):
            result = result["data"]
        value = result.get("serviceable", result.get("is_serviceable"))
        if value is not True and value is not False:
            raise TmsError("serviceability_schema_mismatch")
        return value

    def write(self, awb, action, payload, operation_id):
        return self.request("POST", "/v1/shipments/" + urllib.parse.quote(awb, safe="") + "/" + action,
                            payload, operation_id)


class DemoTransport:
    """Persistent simulator, explicitly labelled in the UI. No external messages."""
    def __init__(self, store):
        self.store, self.lock = store, threading.RLock()

    def __call__(self, method, url, headers, payload, timeout):
        with self.lock:
            return self.handle(method, url, headers, payload)

    def handle(self, method, url, headers, payload):
        parsed = urllib.parse.urlparse(url)
        parts = parsed.path.strip("/").split("/")
        key = headers.get("Idempotency-Key")
        if method == "POST":
            existing = self.store.one("SELECT response FROM demo_writes WHERE id=?", (key,))
            if existing:
                return 200, {}, json.loads(existing["response"])
        if parts[:2] == ["v1", "pincodes"]:
            return 200, {}, {"serviceable": parts[2] not in ("000000", "999999", "110099")}
        if parts == ["v1", "ndr"]:
            query = urllib.parse.parse_qs(parsed.query)
            awb = query.get("awb", [None])[0]
            rows = [json.loads(r["data"]) for r in self.store.all("SELECT data FROM demo_shipments ORDER BY awb")]
            rows = [r["ndr"] for r in rows if (not awb or r["awb"] == awb)]
            p = int(query.get("page", [1])[0]); n = int(query.get("per_page", [50])[0])
            return 200, {}, {"items": rows[(p-1)*n:p*n], "next_page": p+1 if len(rows) > p*n else None}
        if parts[:2] == ["v1", "shipments"]:
            row = self.store.one("SELECT data FROM demo_shipments WHERE awb=?", (parts[2],))
            if not row:
                return 404, {}, {}
            shipment = json.loads(row["data"])
            if method == "GET":
                return 200, {}, shipment
            action = parts[3]
            if action == "reattempt":
                shipment["reattempt"] = payload
                shipment["status"] = "reattempt_scheduled"
            elif action == "address":
                shipment["address"] = payload
            elif action == "payment-mode":
                shipment["payment_mode"] = "prepaid"
            elif action == "rto":
                shipment["status"] = "rto_confirmed"
            elif action == "opt-out":
                shipment["opted_out"] = True
            else:
                return 400, {}, {}
            shipment.setdefault("timeline", []).append({"action": action, "operation_id": key})
            with self.store.connect() as db:
                db.execute("UPDATE demo_shipments SET data=? WHERE awb=?", (encode(shipment), parts[2]))
                db.execute("INSERT INTO demo_writes VALUES(?,?)", (key, encode({"ok": True})))
            return 200, {}, {"ok": True}
        return 404, {}, {}
