"""Explicit live sandbox probe. Creates only a new disposable sandbox tenant.

Does not print the API key or raw shipment. Requires network access. Run manually
or through the workflow_dispatch live-contract job, not on every push.
"""
import io
import json
from pathlib import Path
import sys
import tempfile
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rescue.agent import Engine
from rescue.db import Store
from rescue.nlu import dates
from rescue.tms import TMS_ORIGIN,TmsError,http_transport
from rescue.web import Application


def main():
    report={"kind":"live_sandbox_contract","passed":False,"checks":[]}
    try:
        status,_,tenant=http_transport("POST",TMS_ORIGIN+"/v1/sandbox/tenants",{"Content-Type":"application/json"},
                                      {"name":"ndr-rescue-smoke-"+str(uuid.uuid4())[:8]},15)
        if status not in (200,201):raise TmsError("tenant_create_"+str(status))
        key=tenant.get("api_key") or tenant.get("key")
        if not isinstance(key,str):raise TmsError("tenant_response_schema_mismatch")
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/"live.sqlite3");engine=Engine(store,demo=False);client=engine.client(key)
            fresh=client.request("POST","/v1/sandbox/ndr",{"reason_code":"CUSTOMER_NOT_REACHABLE","language":"en","customer_name":"Synthetic QA"},str(uuid.uuid4()))
            awb=fresh.get("awb") or (fresh.get("shipment") or {}).get("awb") or (fresh.get("ndr") or {}).get("awb")
            if not awb:raise TmsError("sandbox_fixture_schema_mismatch")
            app=Application(engine,enable_eval=True,ops_token="live-probe-in-memory-only")
            def request(path,body):
                raw=json.dumps(body).encode();status_out=[]
                env={"REQUEST_METHOD":"POST","PATH_INFO":path,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw)}
                result=json.loads(b"".join(app(env,lambda status,headers:status_out.append(status))))
                if not status_out[0].startswith(('200','201')):raise TmsError("eval_hook_"+result.get("error","failed"))
                return result
            started=request("/api/eval/conversations",{"awb":awb,"tms_api_key":key});cid=started["conversation_id"]
            report["checks"].append("exact_start_hook")
            request(f"/api/eval/conversations/{cid}/messages",{"text":dates()[-1].isoformat()+" morning"})
            request(f"/api/eval/conversations/{cid}/messages",{"text":"Yes, correct"})
            op=store.one("SELECT * FROM operations WHERE conversation_id=? AND action='reattempt'",(cid,))
            if not op or op["status"]!="succeeded":raise TmsError("write_not_confirmed")
            report["checks"].append("confirmed_reattempt")
            # Explicit same-ID replay verifies the real deduplication contract.
            before=client.shipment(awb)
            client.write(awb,"reattempt",json.loads(op["payload"]),op["id"])
            after=client.shipment(awb)
            if not isinstance(before.get("timeline"),list) or not isinstance(after.get("timeline"),list):
                raise TmsError("timeline_schema_mismatch")
            if len(after["timeline"])!=len(before["timeline"]):raise TmsError("duplicate_write_detected")
            report["checks"].append("replayed_key_no_duplicate_timeline")
            request(f"/api/eval/conversations/{cid}/messages",{"text":"STOP"})
            if not store.one("SELECT id FROM operations WHERE action='opt-out' AND status='succeeded'"):
                raise TmsError("opt_out_unconfirmed")
            report["checks"].append("opt_out_write_confirmed")
            report["passed"]=True
    except TmsError as error:
        report["failure_code"]=error.code
    except Exception:
        report["failure_code"]="unexpected_contract_error"
    Path("live-contract-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if report["passed"] else 1


if __name__=="__main__":sys.exit(main())
