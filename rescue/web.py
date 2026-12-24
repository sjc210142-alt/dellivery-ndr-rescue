"""WSGI API with isolated eval hooks and a same-origin web-chat channel."""
import hmac
import json
import mimetypes
import os
import re
import secrets
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .agent import Engine, InputError
from .db import Store, encode
from .tms import TmsError

STATIC = Path(__file__).resolve().parents[1] / "static"


def mask_text(text, state=None):
    value = str(text)
    if state:
        address = state.get("address", {})
        for raw in address.values():
            if isinstance(raw, str) and len(raw) >= 3:
                value = value.replace(raw, "[PRIVATE]")
    value = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[EMAIL]", value)
    value = re.sub(r"(?<!\d)(?:\+91[ -]?)?[6-9](?:[ -]?\d){9}(?!\d)", "[PHONE]", value)
    value = re.sub(r"(?<!\d)\d{6}(?!\d)", "[PIN]", value)
    return value


class Application:
    def __init__(self, engine, enable_eval=False, ops_token=""):
        self.engine, self.store = engine, engine.store
        self.enable_eval, self.ops_token = enable_eval, ops_token
        self.demo_app = None
        self.sessions = {}
        self.session_lock = threading.Lock()
        self.poll_lock = threading.Lock()
        self.jobs = {"polling": False, "last_import_count": None, "last_error": None}
        self.request_limits, self.request_lock = {}, threading.Lock()

    def auth(self, env):
        if self.engine.demo and not self.ops_token:
            return True
        supplied = env.get("HTTP_AUTHORIZATION", "")
        if self.ops_token and hmac.compare_digest(supplied, "Bearer " + self.ops_token):
            return True
        cookie = SimpleCookie()
        try:
            cookie.load(env.get("HTTP_COOKIE", ""))
            sid = cookie.get("rescue_session")
            with self.session_lock:
                return bool(sid and self.sessions.get(sid.value, 0) > time.time())
        except Exception:
            return False

    def __call__(self, env, start_response):
        path = env.get("PATH_INFO", "/")
        if self.demo_app and (path == "/demo" or path.startswith("/demo/")):
            return self.demo_app(dict(env, PATH_INFO=path[5:] or "/"), start_response)
        response_headers = [("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                            ("Cache-Control", "no-store"), ("X-Frame-Options", "DENY"),
                            ("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")]
        try:
            path, method = env.get("PATH_INFO", "/"), env["REQUEST_METHOD"]
            body = {}
            if method == "POST":
                origin = env.get("HTTP_ORIGIN")
                if origin and urlparse(origin).netloc != env.get("HTTP_HOST"):
                    raise InputError("origin_not_allowed", 403)
                if env.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
                    raise InputError("json_required", 415)
                try:
                    size = int(env.get("CONTENT_LENGTH") or 0)
                except ValueError:
                    raise InputError("invalid_length")
                if not 0 < size <= 16_384:
                    raise InputError("body_too_large_or_empty", 413)
                try:
                    body = json.loads(env["wsgi.input"].read(size))
                except (ValueError, UnicodeError):
                    raise InputError("invalid_json")
                if not isinstance(body, dict):
                    raise InputError("json_object_required")
                # Bound unauthenticated input load. Do not trust X-Forwarded-For.
                ip = env.get("REMOTE_ADDR", "local")
                now = time.time()
                with self.request_lock:
                    if len(self.request_limits) > 10000:
                        self.request_limits = {k:v for k,v in self.request_limits.items() if v[-1] > now-60}
                    bucket = [t for t in self.request_limits.get(ip, []) if t > now-60]
                    if len(bucket) >= 120:
                        raise InputError("request_rate_limit", 429)
                    bucket.append(now)
                    self.request_limits[ip] = bucket
            status, result, extra = self.route(path, method, body, env)
            response_headers.extend(extra)
            if isinstance(result, bytes):
                payload = result
            else:
                payload = encode(result).encode()
                response_headers.append(("Content-Type", "application/json; charset=utf-8"))
        except InputError as error:
            status, payload = error.status, encode({"error": error.code}).encode()
            response_headers.append(("Content-Type", "application/json"))
        except TmsError as error:
            status = 503 if error.retryable else 502
            payload = encode({"error": error.code, "retryable": error.retryable}).encode()
            response_headers.append(("Content-Type", "application/json"))
        except Exception:
            # No request bodies, URLs, credentials, names or exception repr in logs.
            status, payload = 500, b'{"error":"internal_error"}'
            response_headers.append(("Content-Type", "application/json"))
        response_headers.append(("Content-Length", str(len(payload))))
        labels = {200:"OK",201:"Created",202:"Accepted",400:"Bad Request",401:"Unauthorized",403:"Forbidden",404:"Not Found",409:"Conflict",413:"Content Too Large",415:"Unsupported Media Type",429:"Too Many Requests",500:"Internal Server Error",502:"Bad Gateway",503:"Service Unavailable"}
        start_response(f"{status} {labels.get(status, 'Response')}", response_headers)
        return [payload]

    def route(self, path, method, body, env):
        if path == "/healthz" and method == "GET":
            self.store.one("SELECT 1 AS ok")
            return 200, {"ok": True, "mode": "demo" if self.engine.demo else "sandbox", "eval_enabled": self.enable_eval,
                         "intent_mode": "llm_assisted" if self.engine.model.enabled else "deterministic_baseline",
                         "model_status": getattr(self.engine.model, "last_status", "disabled"),
                         "model_successful_calls": getattr(self.engine.model, "successful_calls", 0)}, []
        if path == "/api/session" and method == "POST":
            token = body.get("token", "")
            if not isinstance(token, str) or not self.ops_token or not hmac.compare_digest(token, self.ops_token):
                raise InputError("invalid_ops_token", 401)
            sid = secrets.token_urlsafe(32)
            with self.session_lock:
                self.sessions = {k:v for k,v in self.sessions.items() if v > time.time()}
                self.sessions[sid] = time.time()+8*3600
            secure = "; Secure" if not self.engine.demo else ""
            return 200, {"ok": True}, [("Set-Cookie", f"rescue_session={sid}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800{secure}")]
        if path.startswith("/api/eval/"):
            if not self.enable_eval:
                raise InputError("not_found", 404)
            if path == "/api/eval/conversations" and method == "POST":
                key = body.get("tms_api_key", "")
                if not isinstance(key, str):
                    raise InputError("invalid_tms_api_key")
                return 201, self.engine.start(body.get("awb"), key), []
            match = re.fullmatch(r"/api/eval/conversations/([a-f0-9-]{36})/messages", path)
            if match and method == "POST":
                return 200, self.engine.receive(match[1], body.get("text"), env.get("HTTP_IDEMPOTENCY_KEY")), []
            raise InputError("not_found", 404)
        # Opaque conversation IDs are chat capability tokens. Do not embed them in
        # referrers or logs. Ops list and mutation endpoints require authentication.
        chat = re.fullmatch(r"/api/chat/([a-f0-9-]{36})(/messages)?", path)
        if chat:
            c = self.store.conversation(chat[1])
            if not c:
                raise InputError("not_found", 404)
            if method == "GET" and not chat[2]:
                return 200, {"id": c["id"], "status": c["status"], "language": c["language"],
                             "messages": self.store.all("SELECT id,role,text,created FROM messages WHERE conversation_id=? ORDER BY id", (c["id"],))}, []
            if method == "POST" and chat[2]:
                return 200, self.engine.receive(c["id"], body.get("text"), env.get("HTTP_IDEMPOTENCY_KEY")), []
        if path.startswith("/api/ops/"):
            if not self.auth(env):
                raise InputError("ops_auth_required", 401)
            if path == "/api/ops/metrics" and method == "GET":
                return 200, {**self.engine.metrics(), "jobs": self.jobs}, []
            if path == "/api/ops/conversations" and method == "GET":
                query = parse_qs(env.get("QUERY_STRING", ""))
                rows = self.store.all("SELECT id,awb,brand,reason,language,status,created,updated,resolved_at,reminder_sent FROM conversations ORDER BY updated DESC LIMIT 2500")
                for field in ("status", "language", "brand"):
                    if query.get(field, [""])[0]:
                        rows = [r for r in rows if r[field] == query[field][0]]
                if query.get("q"):
                    needle = query["q"][0].lower()
                    rows = [r for r in rows if needle in (r["awb"] + " " + r["brand"] + " " + r["reason"]).lower()]
                return 200, {"items": rows}, []
            if path == "/api/ops/poll" and method == "POST":
                if self.engine.demo:
                    with self.poll_lock:
                        if self.store.one("SELECT COUNT(*) AS n FROM conversations")["n"] >= 1200:
                            raise InputError("demo_capacity_reached", 409)
                        self.engine.seed(fresh=True)
                        self.jobs["last_import_count"] = 6
                    return 200, {"polling": False, "created": 6}, []
                key = os.getenv("TMS_API_KEY", "") if not self.engine.demo else "demo-key"
                if not key:
                    raise InputError("deployment_tms_key_missing", 409)
                if not self.poll_lock.acquire(blocking=False):
                    return 202, {"polling": True}, []
                self.jobs.update({"polling": True, "last_error": None})
                def poll():
                    try:
                        self.jobs["last_import_count"] = self.engine.poll(key)
                    except TmsError as error:
                        self.jobs["last_error"] = error.code
                    except Exception:
                        self.jobs["last_error"] = "poll_failed"
                    finally:
                        self.jobs["polling"] = False
                        self.poll_lock.release()
                threading.Thread(target=poll, daemon=True).start()
                return 202, {"polling": True}, []
            match = re.fullmatch(r"/api/ops/conversations/([a-f0-9-]{36})(?:/(takeover|messages))?", path)
            if match:
                c = self.store.conversation(match[1])
                if not c:
                    raise InputError("not_found", 404)
                if method == "POST" and match[2] == "takeover":
                    if type(body.get("enabled")) is not bool:
                        raise InputError("boolean_enabled_required")
                    self.engine.takeover(c["id"], body["enabled"])
                    return 200, {"ok": True}, []
                if method == "POST" and match[2] == "messages":
                    self.engine.human_reply(c["id"], body.get("text"))
                    return 200, {"ok": True}, []
                if method == "GET" and not match[2]:
                    messages = self.store.all("SELECT id,role,text,created FROM messages WHERE conversation_id=? ORDER BY id", (c["id"],))
                    for message in messages:
                        # Full transcripts are intentionally hidden in the ops UI. The
                        # customer view remains private to its unguessable chat link.
                        message["text"] = mask_text(message["text"], c["state"])
                    return 200, {"id": c["id"], "awb": c["awb"], "brand": c["brand"], "status": c["status"], "language": c["language"], "reason": c["reason"],
                                 "messages": messages,
                                 "timeline": self.store.all("SELECT kind,detail,created FROM timeline WHERE conversation_id=? ORDER BY id", (c["id"],)),
                                 "operations": self.store.all("SELECT id,action,status,attempts,error_code FROM operations WHERE conversation_id=? ORDER BY created", (c["id"],))}, []
            raise InputError("not_found", 404)
        if method == "GET":
            files = {"/": "index.html", "/chat": "chat.html", "/app.js": "app.js", "/chat.js": "chat.js", "/style.css": "style.css"}
            if path in files:
                file = STATIC / files[path]
                return 200, file.read_bytes(), [("Content-Type", (mimetypes.guess_type(file.name)[0] or "text/plain") + "; charset=utf-8")]
        raise InputError("not_found", 404)


def build_app():
    demo = os.getenv("APP_MODE", "demo") == "demo"
    token = os.getenv("OPS_TOKEN", "")
    if not demo and len(token) < 24:
        raise RuntimeError("Set OPS_TOKEN to at least 24 random characters in sandbox mode")
    database_url = os.getenv("DATABASE_URL", "")
    if os.getenv("RENDER") and not demo and not database_url and not os.getenv("ALLOW_PERSISTENT_SQLITE"):
        raise RuntimeError("Configure DATABASE_URL for durable hosting, or explicitly confirm a persistent SQLite disk")
    store = Store(database_url or os.getenv("DB_PATH", "data/rescue.sqlite3"))
    engine = Engine(store, demo=demo)
    if demo:
        engine.seed()
    elif os.getenv("TMS_API_KEY"):
        engine.client(os.environ["TMS_API_KEY"])
    app = Application(engine, os.getenv("ENABLE_EVAL", "false").lower() == "true", token)
    if not demo and os.getenv("ENABLE_PUBLIC_DEMO", "false").lower() == "true":
        class RulesOnly:
            enabled = False
        demo_engine = Engine(Store(os.getenv("DEMO_DB_PATH", "/tmp/ndr-public-demo.sqlite3")), demo=True, model=RulesOnly())
        demo_engine.seed()
        app.demo_app = Application(demo_engine, enable_eval=False)
    return app


def start_worker(app):
    stop = threading.Event()
    def worker():
        while not stop.is_set():
            try:
                app.engine.tick()
                if app.demo_app:
                    app.demo_app.engine.tick()
            except TmsError as error:
                app.jobs["last_error"] = error.code
            except Exception:
                app.jobs["last_error"] = "worker_failed"
            stop.wait(15)
    def poller():
        while not stop.is_set():
            if not app.engine.demo and os.getenv("TMS_API_KEY") and app.poll_lock.acquire(blocking=False):
                try:
                    app.jobs["polling"] = True
                    app.jobs["last_import_count"] = app.engine.poll(os.environ["TMS_API_KEY"])
                    app.jobs["last_error"] = None
                except TmsError as error:
                    app.jobs["last_error"] = error.code
                except Exception:
                    app.jobs["last_error"] = "poll_failed"
                finally:
                    app.jobs["polling"] = False
                    app.poll_lock.release()
            stop.wait(int(os.getenv("POLL_INTERVAL_SECONDS", "300")))
    threading.Thread(target=worker, name="outbox-and-reminder", daemon=True).start()
    threading.Thread(target=poller, name="ndr-poller", daemon=True).start()
    return stop
