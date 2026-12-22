# Dellivery NDR Rescue

A bounded delivery-recovery pilot: paginated TMS ingestion, multilingual customer chat, explicit confirmation, durable idempotent write-backs, and a live ops console.

**Status:** public source published; regression suite, Docker build, live sandbox contract probe and local browser demo verified on 22 December 2026. Public hosting remains pending. The default demo uses synthetic shipments and a simulated TMS. No claim of live customer recovery is made. See [verification evidence](docs/verification.md).

## Run in one command

```sh
python run.py
```

Open **http://127.0.0.1:8080**. Python 3.11+ is sufficient; no packages are needed for the local demo or tests. Select a shipment and click **Open customer chat**. Data persists in `data/rescue.sqlite3`.

Try two flows:

- `DEMO1001`: send a permitted date and slot, then `Yes, correct`. Verify a single successful re-attempt operation and its timeline.
- `DEMO1002`: send `line1=25 Example Road; city=Chennai; pincode=600095; landmark=near library`, then `ஆம்`. Verify the address write. `STOP` immediately suppresses further automated messages.

The interface labels simulator vs sandbox and rules baseline vs LLM-assisted mode. The repository does not bundle the client pack, customer records or credentials.

## Requirements mapped to implementation

| Requirement | Implementation | Evidence / boundary |
|---|---|---|
| M1 Discovery | [Discovery note](docs/discovery.md), 666 words | Reviewed brief, kickoff, 2,000 events and 300 conversations |
| M2 TMS integration | `rescue/tms.py` | Pagination, persisted pacing, Retry-After/backoff, stable write keys; failure tests |
| M3 Conversations | `rescue/agent.py`, `nlu.py`, `language.py` | English/Hinglish/Hindi/Tamil, reason-specific opening, confirmed outcomes, one reminder then ops |
| M4 Write-back and audit | SQLite outbox and timeline | Unknown response replay, ordered actions, confirmed vs pending distinction |
| M5 Ops console | `static/`, `/api/ops/*` | Filters, conversations, takeover, operation trail and metrics |
| M6 Safety | Policy layer, privacy projection, opt-out | No raw PII in prompts/logs; fixed replies; refund/discount restrictions |
| G1 Evaluation/cost | `scripts/evaluate.py`, cost configuration | 300/300 supplied samples pass offline; actual spend not measured |
| G2 Brand configuration | `config/brands.json` | Allowed actions/languages; one reviewed polite tone (no arbitrary tone generation) |
| Bonus | Pincode endpoint; Hindi/Tamil script replies | Live pincode interoperability still needs sandbox verification |

## Test and evaluate

```sh
python -m unittest discover -s tests -v
node --check static/app.js
node --check static/chat.js
python scripts/evaluate.py /path/to/sample_conversations.jsonl --output docs/eval-results.json
```

The harness runs the actual engine against a local simulated TMS, then compares gold actions **and structured fields**. It verifies that no mutation occurred before confirmation, malformed pincodes were rejected, and silence produced one reminder followed by ops handoff. The fixed replay date is Monday, **21 December 2026 IST**, avoiding stale relative dates and Sunday ambiguity.

Current supplied-set result: **300/300 (100%)**. English 94/94, Hinglish 88/88, Hindi 69/69, Tamil 49/49. See [machine-readable results](docs/eval-results.json) and [evaluation notes](docs/evaluation.md). These samples were inspected while developing the parser; this is a **calibration/regression score, not unseen accuracy**. The LLM is disabled in this replay. Do not extrapolate to real customer language coverage.

The **62 passing regression tests** cover lost success responses, process restart and key replay, concurrent confirmations, throttling, pagination loops, permanent write rejection, human takeover, STOP, invalid dates and unsafe promises. Frontend JavaScript syntax, Python compilation and the Docker build also pass in GitHub Actions. Live browser-to-server checks verified confirmed rescheduling, a single accepted write, queue filtering, human takeover and Tamil STOP acknowledgement with an accepted opt-out write.

## Exact evaluator hooks

Set `APP_MODE=sandbox`, `ENABLE_EVAL=true`, and a strong `OPS_TOKEN`. Use a persistent database. Hooks are disabled by default.

```http
POST /api/eval/conversations
Content-Type: application/json

{"awb":"<sandbox AWB>","tms_api_key":"<sandbox key>"}
```

```json
{"conversation_id":"<id>","messages":[{"text":"..."}]}
```

```http
POST /api/eval/conversations/<id>/messages
Content-Type: application/json

{"text":"Tomorrow morning"}
```

```json
{"messages":[{"text":"..."}]}
```

The message hook processes the turn synchronously, including immediate TMS attempts. Exhausted transient failures produce an honest pending reply and a durable reconciliation task; they never produce a false success. A message `Idempotency-Key` is optional. The TMS mutation ID is always persisted and reused independently of the HTTP request ID.

The evaluator key is bound to that tenant/conversation in memory. After restart, call the start hook with the same AWB/key to rebind and reconcile; the app does not silently use a different tenant's key.

## Production-style deployment

Use the [runbook](docs/deployment.md). Docker, Compose, a Render Blueprint and CI are included. The Render configuration uses a **paid persistent disk**, because losing the write ledger on restart would invalidate the reliability claim. A server-backed app cannot be deployed on GitHub Pages.

Run one worker/replica. Set model credentials for the optional PII-filtered classifier, actual unit costs for meaningful cost reporting, and an HTTPS endpoint. `python scripts/live_smoke.py` verifies the live sandbox contract in a fresh tenant; it must succeed before calling the integration verified. The manual CI workflow can run the same probe from a network-enabled runner.

## Design decisions and limits

- Scheduled rescue means a TMS-accepted re-attempt, not delivered status. RTO and delivery-success rates need mature cohorts.
- No real WhatsApp outbound provider or voice integration is included. The web chat is the customer channel requested in the brief.
- Raw messages/action payloads remain in a private database. Infrastructure must provide encrypted storage and access control. The optional model sees only allowlisted functional words, not raw messages.
- A shared ops token and unguessable customer chat links suit a small sandbox pilot; production needs identity-bound chat sessions and user/brand RBAC.
- The 30-request/minute quota makes a naive full 2,000-shipment backfill incompatible with a universal 30-minute contact SLA. See the discovery note for the capacity trade-off.

Further reading: [architecture](docs/architecture.md), [walkthrough and incident role-play](docs/walkthrough.md), [deployment](docs/deployment.md).
