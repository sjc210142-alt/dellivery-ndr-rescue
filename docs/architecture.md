# Architecture and failure semantics

```mermaid
flowchart TD
    T["TMS NDR feed"] --> P["Paginated poller"]
    P --> S["Durable conversation state"]
    C["Customer web chat"] <--> S
    S --> V["Policy and customer confirmation"]
    V --> O["Persisted write intents"]
    O --> R["Rate-limited retry client"]
    R --> T
    S --> U["Ops console and takeover"]
    O --> U
    R --> A["Append-only event trail"]
    A --> U
```

`rescue/agent.py` owns state transitions. `nlu.py` extracts intent and fields; `language.py` supplies reviewed customer replies in four languages. `tms.py` is the only outbound TMS boundary. `web.py` exposes WSGI endpoints and authorization. SQLite transactions persist conversations, messages, audit events, idempotency IDs and action payloads. The static frontend never receives TMS credentials.

## Mutation protocol

1. Collect fields and validate local policy. Check pincode serviceability. Show the exact proposal, including the retained city, date and slot.
2. A standalone affirmative reply authorises the current proposal. Corrections invalidate the old proposal; an ambiguous message is not consent.
3. Commit the intent and a stable operation UUID before making an HTTP write. Each step of a combined plan has its own ID.
4. Reserve the next tenant rate slot in SQLite. Send `Idempotency-Key`, including on every retry. Retry transport uncertainty, 429 and transient server failures with backoff and jitter. Honour Retry-After; long deferrals remain pending.
5. Mark success only after a 2xx acknowledgement. If all attempts lose their responses, keep the intent pending; customer sees an unverified-update message.
6. After restart, replay the pending operation with its original ID. Upstream deduplication returns the original result instead of scheduling twice. The final state and customer acknowledgement are committed together.

Example A: the TMS schedules Tuesday morning but drops the response. Replaying operation `X-0` retrieves its acknowledgement; no second schedule is made. Example B: a 422 rejects an invalid slot. This is not retried: the operation is blocked and handed to ops.

This is not a distributed exactly-once guarantee. It depends on TMS idempotency retention and durable local storage. Never delete the volume or reset a key to “unstick” a pending write. Writes have eight dispatch rounds before manual review. There is no success inference from a coincidentally matching date on a shipment.

## Concurrency and deployment boundary

One application process, multiple HTTP threads, one shared store. Per-conversation locks serialize customer turns, takeover and background reconciliation. SQLite transactions coordinate persisted state and rate reservations. Run **one Gunicorn worker, one replica**. Process-local locks and temporary evaluator-key bindings do not support multiple workers/replicas. Multi-replica production needs leased jobs, versioned conversation updates and a managed credential vault, not a scaling flag change.

The browser polls every 3 seconds (customer) and 5 seconds (ops); these reads do not call the TMS. A worker checks reminders and pending operations every 15 seconds. Polling is the supported ingestion path; no unauthenticated webhook receiver is exposed. The source-of-truth event IDs prevent duplicate imports.

## States

| State | Meaning | Next action |
|---|---|---|
| collecting | Fields or customer decision missing | Ask one focused question |
| confirming | Exact proposal awaiting consent | Confirm or revise |
| applying | Durable intent, no verified final result yet | Reconcile same operation ID |
| resolved | Recovery action accepted | Allow a new explicit follow-up action |
| returned | RTO accepted | Close; still honour STOP |
| human | Automation paused | Operator reply or resume |
| opted_out | Local suppression active | Retry only upstream opt-out |
| closed_abuse | Chat closed, shipment unchanged | No more automated replies |

An address update or prepaid switch alone is not a scheduled rescue. A later explicit date request can produce a separately confirmed re-attempt. Combined address/date requests execute address first. A partially successful plan is visible in the operation ledger; the app never claims all steps succeeded if one did not.

## Privacy boundary

Raw customer messages and action payloads stay in the local database, never in application logs or LLM prompts. Timeline metadata is controlled codes, not arbitrary TMS responses. The model sees only an allowlisted functional-word projection; every other span becomes `[REDACTED]`. It returns a constrained intent vote, never customer-visible claims or tool calls. All mutating actions remain behind validation and confirmation.

Ops authentication uses an environment secret or an HttpOnly/SameSite session. Chat IDs are high-entropy bearer capabilities kept in URL fragments. Treat a customer chat link like a password; anyone holding it can participate. The evaluator endpoints intentionally match the provided unauthenticated test contract and are disabled by default. Deploy them only against sandbox credentials. A real multi-brand launch requires per-user roles, identity-bound chat access, expiry, retention enforcement and encryption at rest supplied by infrastructure.
