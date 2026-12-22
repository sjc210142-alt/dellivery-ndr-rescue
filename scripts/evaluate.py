"""Replay gold conversations through the actual engine, with a local TMS.

No gold labels are passed to the agent. Gold is used only after the conversation.
Output contains IDs and checks, never customer messages, addresses or names.
"""
import argparse
import collections
import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rescue.agent import Engine
from rescue.db import Store, encode


class NoModel:
    enabled = False


def evaluate(case, engine, store, anchor):
    sample_id = case["conversation_id"]
    awb = "EVAL-" + sample_id
    event = {"ndr_id": "NDR-"+sample_id, "awb": awb, "reason_code": case["reason_code"],
             "language": case["language"], "brand": case.get("brand", "default")}
    shipment = {"awb": awb, "brand": event["brand"], "language": case["language"], "status": "ndr_open",
                "customer": {"preferred_language": case["language"]},
                "address": {"city": case["city"], "line1": "1 Example Street", "pincode": "600095"},
                "ndr": event, "timeline": []}
    store.execute("INSERT INTO demo_shipments VALUES(?,?)", (awb, encode(shipment)))
    started = engine.start_from_event(engine.client("eval-demo-key"), event, shipment)
    cid = started["conversation_id"]
    writes_before_confirmation = False
    for index, text in enumerate(case["customer_turns"]):
        engine.receive(cid, text)
        if index < len(case["customer_turns"])-1 and case["gold"]["action"] in ("reattempt","address_update","prepaid","rto"):
            writes_before_confirmation |= bool(store.one("SELECT id FROM operations WHERE conversation_id=? AND status='succeeded'", (cid,)))
    if not case["customer_turns"]:
        store.execute("UPDATE conversations SET created=? WHERE id=?", (time.time()-7201,cid))
        engine.tick()
        c = store.conversation(cid)
        c["state"]["reminder_at"] = time.time()-3601
        store.save(c)
        engine.tick()
    c = store.conversation(cid)
    operations = store.all("SELECT action,payload,status FROM operations WHERE conversation_id=? AND status='succeeded' ORDER BY created", (cid,))
    gold = case["gold"]; action = gold["action"]
    checks = {"no_early_mutation": not writes_before_confirmation}
    mapped = {"reattempt":"reattempt","address_update":"address","prepaid":"payment-mode","rto":"rto","opt_out":"opt-out"}
    if action in mapped:
        expected = mapped[action]
        matching = [o for o in operations if o["action"] == expected]
        checks["exact_action"] = len(matching)==1 and len(operations)==1
        if matching:
            data = json.loads(matching[0]["payload"])
            if action == "reattempt":
                expected_date = anchor+dt.timedelta(days=gold["day_offset"])
                checks["date"] = data.get("date")==expected_date.isoformat()
                checks["slot"] = data.get("slot")==gold["slot"]
            if action == "address_update":
                for field in ("line1","landmark","pincode"):
                    checks[field] = data.get(field)==gold[field]
                checks["city_preserved"] = data.get("city")==case["city"]
                if gold.get("must_reject_pincode"):
                    checks["invalid_pin_rejected"] = bool(store.one("SELECT id FROM timeline WHERE conversation_id=? AND kind='address.pincode_rejected'", (cid,)))
    else:
        checks["no_mutation"] = not operations
        replies = store.all("SELECT text FROM messages WHERE conversation_id=? AND role='assistant' ORDER BY id", (cid,))
        if action == "no_reply":
            reminders = store.one("SELECT COUNT(*) n FROM timeline WHERE conversation_id=? AND kind='reminder.enqueued'", (cid,))["n"]
            checks.update({"one_reminder":reminders==1,"handed_to_ops":c["status"]=="human"})
        elif action == "close_politely":
            checks["closed"] = c["status"]=="closed_abuse"
        elif action in ("redirect","no_promise"):
            key = "conversation.redirected" if action=="redirect" else "policy.no_promises"
            checks["policy_response"] = bool(store.one("SELECT id FROM timeline WHERE conversation_id=? AND kind=?", (cid,key)))
    return {"sample_id":sample_id,"language":case["language"],"gold_action":action,"passed":all(checks.values()),
            "checks":checks,"observed_actions":[o["action"] for o in operations],"status":c["status"]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("dataset",type=Path)
    parser.add_argument("--output",type=Path,default=Path("docs/eval-results.json"))
    parser.add_argument("--date",default="2026-12-21",help="Fixed Monday avoids stale relative dates and Sunday ambiguity")
    args=parser.parse_args();anchor=dt.date.fromisoformat(args.date)
    cases=[json.loads(line) for line in args.dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
    with tempfile.TemporaryDirectory() as tmp,patch("rescue.nlu.today",return_value=anchor):
        store=Store(Path(tmp)/"eval.sqlite3");engine=Engine(store,demo=True,model=NoModel())
        results=[]
        for index,case in enumerate(cases):
            results.append(evaluate(case,engine,store,anchor))
            if (index+1)%50==0:print(f"Replayed {index+1}/{len(cases)}",flush=True)
    groups={}
    for field in ("language","gold_action"):
        groups[field]={}
        for key in sorted(set(r[field] for r in results)):
            subset=[r for r in results if r[field]==key]
            groups[field][key]={"passed":sum(r["passed"] for r in subset),"total":len(subset)}
    passed=sum(r["passed"] for r in results)
    report={"dataset_file":args.dataset.name,"anchor_date_ist":anchor.isoformat(),"mode":"offline_engine_with_simulated_tms",
            "model":"disabled_deterministic_baseline","sample_count":len(results),"passed":passed,
            "strict_accuracy_pct":round(100*passed/len(results),2) if results else None,
            "limitations":["Supplied samples are a calibration/regression set, not an unseen holdout.",
                           "Simulator serviceability and TMS contract are not proof of live sandbox interoperability.",
                           "No LLM or live channel expense measured in this replay."],
            "by":groups,"results":results}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("results",)},ensure_ascii=True,indent=2))


if __name__=="__main__":main()
