import datetime as dt
import json
import os
import re
import statistics
import threading
import time
import uuid
from pathlib import Path

from .db import encode
from .language import normal_language, say
from .nlu import IntentModel, classify, dates, extract_address, extract_schedule, language, today
from .tms import DemoTransport, RateLimiter, TmsClient, TmsError, tenant_id


class InputError(Exception):
    def __init__(self, code, status=400):
        super().__init__(code)
        self.code, self.status = code, status


DEFAULT_POLICY = {"allowed_actions": ["reattempt", "address", "payment-mode", "rto"],
                  "languages": ["en", "hi", "hinglish", "ta"], "tone": "polite_concise"}


def reason_group(reason):
    value = str(reason).lower().replace("_", " ").replace("-", " ")
    if value == "cod not ready":
        return "cod_reason"
    if value == "future delivery requested":
        return "future_reason"
    if any(x in value for x in ("address", "pincode", "landmark")):
        return "address_reason"
    if any(x in value for x in ("not ordered", "not order", "did not order")):
        return "not_ordered"
    if any(x in value for x in ("refus", "reject", "cash", "payment")):
        return "refused_reason"
    if any(x in value for x in ("unreach", "not reachable", "unavail", "not available", "no answer", "door locked", "customer absent")):
        return "unreachable"
    return None


class Engine:
    def __init__(self, store, demo=True, client_factory=None, model=None):
        self.store, self.demo = store, demo
        self.limiter = RateLimiter(store, interval=0 if demo else 2.1)
        self.demo_transport = DemoTransport(store)
        self.clients, self.locks = {}, {}
        self.lock_guard = threading.Lock()
        self.client_factory = client_factory
        self.model = model or IntentModel()
        policy_file = Path(__file__).resolve().parents[1] / "config" / "brands.json"
        self.policies = json.loads(policy_file.read_text(encoding="utf-8")) if policy_file.exists() else {}

    def lock(self, key):
        with self.lock_guard:
            return self.locks.setdefault(key, threading.RLock())

    def client(self, key):
        if not key or len(key) > 1024:
            raise InputError("tms_api_key_required")
        tenant = tenant_id(key)
        if tenant not in self.clients:
            if self.client_factory:
                self.clients[tenant] = self.client_factory(key)
            else:
                self.clients[tenant] = TmsClient(key, self.limiter, **({"transport": self.demo_transport} if self.demo else {}))
        return self.clients[tenant]

    def policy(self, c):
        return {**DEFAULT_POLICY, **self.policies.get(c["brand"], {})}

    def add_reply(self, c, key, **values):
        text = say(key, c["language"], **values)
        self.store.message(c["id"], "assistant", text)
        cost = float(os.getenv("CHANNEL_COST_INR", "0"))
        if cost:
            self.store.execute("INSERT INTO costs(conversation_id,kind,amount,created) VALUES(?,?,?,?)",
                               (c["id"], "channel", cost, time.time()))
        return {"text": text}

    def start(self, awb, key):
        if not isinstance(awb, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", awb):
            raise InputError("invalid_awb")
        client = self.client(key)
        with self.lock(client.tenant + ":" + awb):
            existing = self.store.one("SELECT id FROM conversations WHERE tenant=? AND awb=? ORDER BY created DESC LIMIT 1",
                                      (client.tenant, awb))
            # Rebind the key on process restart before checking an open NDR; the first
            # successful write may have closed the upstream event already.
            if existing:
                c = self.store.conversation(existing["id"])
                if c["status"] == "applying":
                    with self.lock(c["id"]):
                        self.apply_pending(c)
                messages = self.store.all("SELECT text FROM messages WHERE conversation_id=? AND role='assistant' ORDER BY id", (c["id"],))
                return {"conversation_id": c["id"], "messages": messages}
            events = list(client.ndrs(awb=awb))
            if not events:
                raise InputError("open_ndr_not_found", 404)
            event = events[-1]
            shipment = client.shipment(awb)
            return self.start_from_event(client, event, shipment)

    def start_from_event(self, client, event, shipment):
        awb = str(event.get("awb", shipment.get("awb", "")))
        event_id = str(event.get("id", event.get("event_id", event.get("ndr_id", "open"))))
        existing = self.store.one("SELECT id FROM conversations WHERE tenant=? AND awb=? AND event_id=?", (client.tenant, awb, event_id))
        if existing:
            return {"conversation_id": existing["id"], "messages": []}
        customer = shipment.get("customer") if isinstance(shipment.get("customer"), dict) else event.get("customer", {})
        lang = normal_language(event.get("language") or shipment.get("language") or customer.get("preferred_language") or customer.get("language") or "en")
        if lang not in ("en", "hi", "ta", "hinglish"):
            lang = "en"
        reason = event.get("reason_code", event.get("reason", "unknown"))
        brand = shipment.get("brand_id", event.get("brand_id", shipment.get("brand", event.get("brand", "default"))))
        if isinstance(brand, dict):
            brand = brand.get("id", "default")
        cid, now = str(uuid.uuid4()), time.time()
        source_address = shipment.get("address", event.get("address", {}))
        state = {"draft": {}, "plan": [], "unknown_count": 0, "finalized": False,
                 "address": {"city": source_address.get("city", "")} if isinstance(source_address, dict) else {},
                 "source_status": shipment.get("status", "unknown")}
        opted_out = shipment.get("opted_out") is True or shipment.get("opt_out") is True
        status = "opted_out" if opted_out else "collecting"
        self.store.execute("INSERT INTO conversations(id,tenant,awb,event_id,brand,reason,language,status,state,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                           (cid, client.tenant, awb, event_id, str(brand), str(reason), lang, status, encode(state), now, now))
        c = self.store.conversation(cid)
        self.store.event(cid, "ndr.received", {"reason": reason_group(reason) or "unknown"})
        if opted_out:
            self.store.event(cid, "contact.suppressed", {"reason": "tms_opt_out"})
            return {"conversation_id": cid, "messages": []}
        group = reason_group(reason)
        if group is None or c["language"] not in self.policy(c)["languages"]:
            c["status"] = "human"
            self.store.save(c)
            return {"conversation_id": cid, "messages": [self.add_reply(c, "human")]}
        replies = [self.add_reply(c, "intro", reason=say(group, lang))]
        if group == "address_reason":
            c["state"]["collect"] = "address"
        elif group in ("unreachable", "future_reason"):
            c["state"]["collect"] = "schedule"
            replies.append(self.add_reply(c, "slot", dates=self.date_options()))
        self.store.save(c)
        return {"conversation_id": cid, "messages": replies}

    @staticmethod
    def date_options():
        return ", ".join(d.isoformat() for d in dates())

    def summary(self, c, plan=None):
        parts = []
        for step in plan if plan is not None else c["state"].get("plan", []):
            action, data = step["action"], step["payload"]
            if action == "reattempt":
                slot = {"en": {}, "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
                        "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
                        "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"}}.get(c["language"], {}).get(data["slot"], data["slot"])
                parts.append(say("reattempt", c["language"], date=data["date"], slot=slot))
            elif action == "address":
                parts.append(say("address_summary", c["language"], **data))
            elif action == "payment-mode":
                parts.append(say("prepaid", c["language"]))
            elif action == "rto":
                parts.append(say("return", c["language"]))
        return " | ".join(parts)

    def propose(self, c, plan):
        if any(step["action"] not in self.policy(c)["allowed_actions"] for step in plan):
            return self.handoff(c, "brand_action_disallowed")
        c["state"]["plan"] = plan
        c["state"]["proposal_id"] = str(uuid.uuid4())
        c["status"] = "confirming"
        self.store.save(c)
        self.store.event(c["id"], "proposal.created", {"actions": [s["action"] for s in plan]})
        return [self.add_reply(c, "confirm", summary=self.summary(c))]

    def handoff(self, c, reason):
        c["state"]["resume_status"] = c["status"]
        c["status"] = "human"
        self.store.save(c)
        self.store.event(c["id"], "human.requested", {"reason": reason})
        return [self.add_reply(c, "human")]

    def stop(self, c):
        if c["status"] == "opted_out":
            return []
        # Opt-out is immediate locally, even when the upstream is unavailable.
        # Unsent intents are cancelled; uncertain writes are left for ops review.
        with self.store.connect() as db:
            db.execute("UPDATE operations SET status=CASE WHEN attempts=0 THEN 'cancelled' ELSE 'uncertain_review' END WHERE conversation_id=? AND status='pending'", (c["id"],))
            db.execute("INSERT INTO operations(id,conversation_id,action,payload,status,created) VALUES(?,?,?,?,?,?)",
                       (str(uuid.uuid4()), c["id"], "opt-out", "{}", "pending", time.time()))
            c["status"] = "opted_out"
            c["state"]["plan"] = []
            db.execute("UPDATE conversations SET status=?,state=?,updated=? WHERE id=?", (c["status"], encode(c["state"]), time.time(), c["id"]))
        self.store.event(c["id"], "customer.opted_out")
        reply = self.add_reply(c, "stop")
        self.apply_pending(c)
        return [reply]

    def receive(self, cid, text, request_id=None):
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise InputError("message_must_be_1_to_4000_characters")
        if request_id and (len(request_id) > 100 or not re.fullmatch(r"[\w-]+", request_id)):
            raise InputError("invalid_request_id")
        with self.lock(cid):
            c = self.store.conversation(cid)
            if not c:
                raise InputError("conversation_not_found", 404)
            if request_id:
                cached = self.store.one("SELECT response FROM dedup_messages WHERE conversation_id=? AND request_id=?", (cid, request_id))
                if cached:
                    return json.loads(cached["response"])
            before = self.store.one("SELECT COALESCE(MAX(id),0) AS n FROM messages WHERE conversation_id=?", (cid,))["n"]
            self.store.message(cid, "customer", text.strip())
            self.store.execute("UPDATE conversations SET customer_replied=1,updated=? WHERE id=?", (time.time(), cid))
            self.store.event(cid, "customer.message_received")
            c["language"] = language(text, c["language"])
            intent = classify(text)
            if intent == "stop":
                self.stop(c)
            elif c["status"] == "resolved" and intent in ("schedule", "address", "prepaid", "return"):
                # An accepted address/payment update may be followed by a separate
                # delivery-slot request. A repeated YES is never a new intent.
                c["status"] = "collecting"
                c["state"].update({"plan": [], "draft": {}, "address": {}, "finalized": False})
                c["state"].pop("collect", None)
                self.collect(c, text, intent)
            elif c["status"] in ("opted_out", "closed_abuse", "human", "resolved", "returned"):
                self.store.save(c)
            elif intent == "human":
                self.handoff(c, "customer_request")
            elif intent == "abuse":
                c["status"] = "closed_abuse"
                self.store.save(c)
                self.store.event(cid, "conversation.closed", {"reason": "abuse_no_order_cancellation"})
                self.add_reply(c, "abuse")
            elif c["status"] == "applying":
                self.apply_pending(c)
                if self.store.conversation(cid)["status"] == "applying":
                    self.add_reply(c, "pending")
            elif intent == "refund":
                self.add_reply(c, "refund")
                self.store.event(cid, "policy.no_promises")
                self.store.save(c)
            elif intent == "off_topic":
                self.add_reply(c, "clarify")
                self.store.event(cid, "conversation.redirected")
                self.store.save(c)
            elif c["status"] == "confirming" and intent == "yes":
                self.confirm(c)
            elif c["status"] == "confirming" and intent == "no":
                c["state"].update({"plan": [], "draft": {}, "address": {}})
                c["state"].pop("collect", None)
                c["status"] = "collecting"
                self.store.save(c)
                self.add_reply(c, "correction")
            else:
                self.collect(c, text, intent)
            replies = self.store.all("SELECT text FROM messages WHERE conversation_id=? AND role='assistant' AND id>? ORDER BY id", (cid, before))
            result = {"messages": replies}
            if request_id:
                self.store.execute("INSERT INTO dedup_messages VALUES(?,?,?)", (cid, request_id, encode(result)))
            return result

    def collect(self, c, text, intent):
        state = c["state"]
        if intent == "unknown" and self.model.enabled:
            predicted, usage = self.model.classify(text)
            if predicted:
                intent = predicted
            amount = (usage.get("prompt_tokens", 0) * float(os.getenv("LLM_INPUT_INR_PER_MILLION", "0")) + usage.get("completion_tokens", 0) * float(os.getenv("LLM_OUTPUT_INR_PER_MILLION", "0"))) / 1_000_000
            self.store.execute("INSERT INTO costs(conversation_id,kind,amount,created) VALUES(?,?,?,?)", (c["id"], "llm", amount, time.time()))
        if intent == "human":
            return self.handoff(c, "model_requested")
        if intent == "return" or (intent == "no" and reason_group(c["reason"]) in ("not_ordered", "refused_reason")):
            return self.propose(c, [{"action": "rto", "payload": {"reason": "customer_confirmed_refusal"}}])
        if intent == "prepaid":
            return self.propose(c, [{"action": "payment-mode", "payload": {"mode": "prepaid"}}])
        # Corrections invalidate the previous proposal before collecting new values.
        if c["status"] == "confirming":
            c["status"] = "collecting"
            state["plan"] = []
        if intent == "address" or state.get("collect") == "address":
            state["collect"] = "address"
            state["address"] = extract_address(text, state.get("address"))
            address = state["address"]
            if address.get("pincode") and not re.fullmatch(r"[1-9]\d{5}", address["pincode"]):
                self.store.save(c)
                self.store.event(c["id"], "address.pincode_rejected", {"reason": "invalid_format"})
                return [self.add_reply(c, "pincode")]
            if all(address.get(k) for k in ("line1", "city", "pincode", "landmark")):
                client = self.clients.get(c["tenant"])
                if not client:
                    return self.handoff(c, "credential_rebind_required")
                try:
                    serviceable = client.serviceable(address["pincode"])
                except TmsError:
                    self.store.save(c)
                    return [self.add_reply(c, "pending")]
                if not serviceable:
                    self.store.save(c)
                    return [self.add_reply(c, "unserviceable")]
                plan = [{"action": "address", "payload": dict(address)}]
                schedule = extract_schedule(text)
                if "date" in schedule and "slot" in schedule and not schedule.get("ambiguous_slot"):
                    plan.append({"action": "reattempt", "payload": {"date": schedule["date"], "slot": schedule["slot"], "note": "Customer confirmed address and slot"}})
                return self.propose(c, plan)
            self.store.save(c)
            if intent == "unknown":
                self.store.event(c["id"], "conversation.redirected")
            return [self.add_reply(c, "address")]
        if intent in ("schedule", "yes") or state.get("collect") == "schedule":
            state["collect"] = "schedule"
            extracted = extract_schedule(text)
            if extracted.pop("invalid_date", False):
                state["draft"].pop("date", None)
                self.store.save(c)
                return [self.add_reply(c, "invalid_date", dates=self.date_options())]
            if extracted.pop("ambiguous_slot", False):
                state["draft"].pop("slot", None)
                self.store.save(c)
                return [self.add_reply(c, "slot", dates=self.date_options())]
            state["draft"].update(extracted)
            if "date" in state["draft"] and "slot" in state["draft"]:
                return self.propose(c, [{"action": "reattempt", "payload": {**state["draft"], "note": "Customer confirmed via NDR Rescue"}}])
            self.store.save(c)
            if not extracted or intent == "unknown":
                self.store.event(c["id"], "conversation.redirected")
            return [self.add_reply(c, "slot", dates=self.date_options())]
        state["unknown_count"] = state.get("unknown_count", 0) + 1
        if state["unknown_count"] >= 3:
            return self.handoff(c, "three_unclear_turns")
        self.store.save(c)
        self.store.event(c["id"], "conversation.redirected")
        return [self.add_reply(c, "clarify")]

    def confirm(self, c):
        plan = c["state"].get("plan", [])
        if not plan:
            return self.handoff(c, "missing_plan")
        for step in plan:
            if step["action"] not in self.policy(c)["allowed_actions"]:
                return self.handoff(c, "brand_policy_changed")
            if step["action"] == "reattempt" and dt.date.fromisoformat(step["payload"]["date"]) not in dates():
                c["status"] = "collecting"
                c["state"].update({"plan": [], "draft": {}, "collect": "schedule"})
                self.store.save(c)
                return [self.add_reply(c, "invalid_date", dates=self.date_options())]
        # Intent and stable write IDs are committed BEFORE touching the remote TMS.
        with self.store.connect() as db:
            for index, step in enumerate(plan):
                op_id = c["state"]["proposal_id"] + "-" + str(index)
                db.execute("INSERT INTO operations(id,conversation_id,action,payload,created) VALUES(?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                           (op_id, c["id"], step["action"], encode(step["payload"]), time.time()))
            c["status"] = "applying"
            db.execute("UPDATE conversations SET status=?,state=?,updated=? WHERE id=?", (c["status"], encode(c["state"]), time.time(), c["id"]))
            db.execute("INSERT INTO timeline(conversation_id,kind,detail,created) VALUES(?,?,?,?)", (c["id"], "customer.confirmed", encode({"actions": [s["action"] for s in plan]}), time.time()))
        self.apply_pending(c)
        if self.store.conversation(c["id"])["status"] == "applying":
            self.add_reply(c, "pending")

    def apply_pending(self, c):
        client = self.clients.get(c["tenant"])
        if not client or c["status"] not in ("applying", "opted_out"):
            return
        operations = self.store.all("SELECT * FROM operations WHERE conversation_id=? AND status='pending' ORDER BY created,id", (c["id"],))
        for op in operations:
            if c["status"] == "opted_out" and op["action"] != "opt-out":
                continue
            # A persisted count counts dispatch rounds; individual HTTP retries retain ID.
            if op["attempts"] >= 8:
                self.store.execute("UPDATE operations SET status='uncertain_review',error_code='retry_budget_exhausted' WHERE id=?", (op["id"],))
                if c["status"] != "opted_out":
                    self.handoff(c, "retry_budget_exhausted")
                return
            with self.store.connect() as db:
                db.execute("UPDATE operations SET attempts=attempts+1 WHERE id=?", (op["id"],))
                db.execute("INSERT INTO timeline(conversation_id,kind,detail,created) VALUES(?,?,?,?)",
                           (c["id"], "tms.write_dispatched", encode({"action": op["action"], "operation_id": op["id"], "round": op["attempts"]+1}), time.time()))
            try:
                client.write(c["awb"], op["action"], json.loads(op["payload"]), op["id"])
            except TmsError as error:
                self.store.execute("UPDATE operations SET error_code=?,status=? WHERE id=?", (error.code, "pending" if error.retryable else "blocked", op["id"]))
                self.store.event(c["id"], "tms.write_pending" if error.retryable else "tms.write_rejected", {"action": op["action"], "code": error.code, "operation_id": op["id"]})
                if not error.retryable and c["status"] != "opted_out":
                    self.handoff(c, "upstream_rejected")
                return
            with self.store.connect() as db:
                db.execute("UPDATE operations SET status='succeeded',completed=?,error_code=NULL WHERE id=?", (time.time(), op["id"]))
                db.execute("INSERT INTO timeline(conversation_id,kind,detail,created) VALUES(?,?,?,?)",
                           (c["id"], "tms.write_confirmed", encode({"action": op["action"], "operation_id": op["id"]}), time.time()))
        pending = self.store.one("SELECT COUNT(*) AS n FROM operations WHERE conversation_id=? AND status NOT IN ('succeeded','cancelled')", (c["id"],))["n"]
        if c["status"] == "applying" and not pending and not c["state"].get("finalized"):
            returned = any(s["action"] == "rto" for s in c["state"]["plan"])
            c["status"], c["resolved_at"] = "returned" if returned else "resolved", time.time()
            c["state"]["finalized"] = True
            text = say("return_done", c["language"]) if returned else say("done", c["language"], summary=self.summary(c))
            # Terminal state and customer confirmation message commit together.
            with self.store.connect() as db:
                db.execute("UPDATE conversations SET status=?,state=?,resolved_at=?,updated=? WHERE id=?", (c["status"], encode(c["state"]), c["resolved_at"], time.time(), c["id"]))
                db.execute("INSERT INTO messages(conversation_id,role,text,created) VALUES(?,?,?,?)", (c["id"], "assistant", text, time.time()))
                db.execute("INSERT INTO timeline(conversation_id,kind,detail,created) VALUES(?,?,?,?)", (c["id"], "conversation.resolved", encode({"outcome": c["status"]}), time.time()))

    def takeover(self, cid, enabled):
        with self.lock(cid):
            c = self.store.conversation(cid)
            if not c:
                raise InputError("conversation_not_found", 404)
            if enabled:
                if c["status"] in ("opted_out", "closed_abuse", "returned", "resolved"):
                    raise InputError("conversation_closed", 409)
                if c["status"] != "human":
                    c["state"]["resume_status"] = c["status"]
                    c["status"] = "human"
            elif c["status"] == "human":
                c["status"] = c["state"].pop("resume_status", "collecting")
                if c["status"] == "human":
                    c["status"] = "collecting"
            self.store.save(c)
            self.store.event(cid, "human.takeover" if enabled else "human.released")

    def human_reply(self, cid, text):
        with self.lock(cid):
            c = self.store.conversation(cid)
            if not c or c["status"] != "human":
                raise InputError("takeover_required", 409)
            if not isinstance(text, str) or not 1 <= len(text.strip()) <= 2000:
                raise InputError("invalid_message")
            # Conservative pilot: operator promises are blocked too.
            if re.search(r"refund|discount|cashback|free delivery|रिफंड|छूट|मुफ्त डिलीवरी|பணத்திருப்ப|தள்ளுபடி|இலவச டெலிவரி", text, re.I):
                raise InputError("refund_or_discount_message_blocked")
            self.store.message(cid, "operator", text.strip())
            self.store.event(cid, "human.message_sent")

    def tick(self):
        due = time.time() - int(os.getenv("REMINDER_AFTER_SECONDS", "3600"))
        rows = self.store.all("SELECT id FROM conversations WHERE status IN ('collecting','confirming','applying','opted_out')")
        for row in rows:
            with self.lock(row["id"]):
                c = self.store.conversation(row["id"])
                if c["status"] in ("applying", "opted_out"):
                    self.apply_pending(c)
                elif c["created"] <= due and not c["customer_replied"] and not c["reminder_sent"]:
                    # One atomic durable channel enqueue; no second reminder on restart.
                    with self.store.connect() as db:
                        c["state"]["reminder_at"] = time.time()
                        updated = db.execute("UPDATE conversations SET reminder_sent=1,state=? WHERE id=? AND reminder_sent=0 AND customer_replied=0", (encode(c["state"]), c["id"])).rowcount
                        if updated:
                            db.execute("INSERT INTO messages(conversation_id,role,text,created) VALUES(?,?,?,?)", (c["id"], "assistant", say("reminder", c["language"]), time.time()))
                            db.execute("INSERT INTO timeline(conversation_id,kind,detail,created) VALUES(?,?,?,?)", (c["id"], "reminder.enqueued", "{}", time.time()))
                elif c["reminder_sent"] and not c["customer_replied"] and c["state"].get("reminder_at", time.time()) <= due:
                    # Hand to ops after the single reminder's response window, without
                    # sending a second customer message or cancelling the shipment.
                    c["state"]["resume_status"] = c["status"]
                    c["status"] = "human"
                    self.store.save(c)
                    self.store.event(c["id"], "human.requested", {"reason": "no_reply_after_one_reminder"})

    def poll(self, key):
        client = self.client(key)
        count = 0
        for event in client.ndrs():
            awb = str(event.get("awb", ""))
            eid = str(event.get("id", event.get("event_id", event.get("ndr_id", "open"))))
            with self.lock(client.tenant + ":" + awb):
                exists = self.store.one("SELECT id FROM conversations WHERE tenant=? AND awb=? AND event_id=?", (client.tenant, awb, eid))
                if not exists:
                    self.start_from_event(client, event, client.shipment(awb))
                    count += 1
        return count

    def metrics(self):
        rows = self.store.all("SELECT status,created,resolved_at FROM conversations")
        total = len(rows)
        contacted = self.store.one("SELECT COUNT(DISTINCT conversation_id) AS n FROM messages WHERE role='assistant'")["n"]
        reached = self.store.one("SELECT COUNT(*) AS n FROM conversations WHERE customer_replied=1")["n"]
        resolved = sum(r["status"] in ("resolved", "returned") for r in rows)
        rescued = self.store.one("SELECT COUNT(DISTINCT o.conversation_id) AS n FROM operations o JOIN conversations c ON c.id=o.conversation_id WHERE o.status='succeeded' AND o.action='reattempt' AND c.status='resolved'")["n"]
        durations = [r["resolved_at"]-r["created"] for r in rows if r["resolved_at"]]
        cost = self.store.one("SELECT COALESCE(SUM(amount),0) AS n FROM costs")["n"]
        return {"total": total, "contacted": contacted, "replied": reached, "resolved": resolved,
                "rescued": rescued, "rescued_pct": round(100*rescued/total, 1) if total else 0,
                "mean_resolution_seconds": round(sum(durations)/len(durations)) if durations else None,
                "median_resolution_seconds": round(statistics.median(durations)) if durations else None,
                "measured_cost_inr": round(cost, 4), "cost_per_scheduled_rescue_inr": round(cost/rescued, 4) if rescued else None,
                "cost_configured": bool(float(os.getenv("CHANNEL_COST_INR", "0")) or float(os.getenv("LLM_INPUT_INR_PER_MILLION", "0"))),
                "estimated_rto_exposure_low_inr": rescued*150, "estimated_rto_exposure_high_inr": rescued*200,
                "delivery_success_rate": None, "rto_rate": None,
                "definitions": {"rescued": "Re-attempt accepted by TMS, not verified delivery", "contacted": "First message enqueued in web chat, not delivery/read receipt", "rto_rate": "Requires a mature delivery cohort; not available from these actions"}}

    def seed(self, fresh=False):
        samples = [("DEMO1001", "UNREACHABLE", "en", "Northstar"), ("DEMO1002", "WRONG_ADDRESS", "ta", "Everyday"),
                   ("DEMO1003", "CUSTOMER_REFUSED", "hinglish", "Northstar"), ("DEMO1004", "NOT_ORDERED", "hi", "Everyday"),
                   ("DEMO1005", "UNREACHABLE", "ta", "Northstar"), ("DEMO1006", "ADDRESS_INCOMPLETE", "en", "Everyday")]
        suffix = "-" + uuid.uuid4().hex[:8] if fresh else ""
        for awb, reason, lang, brand in samples:
            awb += suffix
            data = {"awb": awb, "brand": brand, "language": lang, "status": "ndr_open",
                    "address": {"line1": "10 Example Street", "city": "Chennai", "pincode": "600095", "landmark": "Example library"},
                    "ndr": {"id": "event-"+awb, "awb": awb, "reason_code": reason, "language": lang, "brand_id": brand}, "timeline": []}
            self.store.execute("INSERT INTO demo_shipments VALUES(?,?) ON CONFLICT(awb) DO NOTHING", (awb, encode(data)))
            self.start(awb, "demo-key")
