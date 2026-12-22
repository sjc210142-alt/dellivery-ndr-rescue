# Runbook and deployment

## Local demo — no packages required

Requires Python 3.11+. Run `python run.py` and open `http://127.0.0.1:8080`.
Six synthetic shipments are seeded once. Select one and open its customer chat.
The default mode uses a persistent simulator, clearly labelled in the UI.
Use `PORT=8765` if port 8080 is already used. On PowerShell: `$env:PORT='8765'; python run.py`.

The app reads environment variables. It does not silently load `.env`; Docker
Compose can use `.env` for interpolation. Keep secrets out of terminal history,
source, screenshots, submitted files and logs. The `.env.example` has names only.

## Real sandbox

1. Create a sandbox tenant using `POST https://d2fx6o52qv8n2b.cloudfront.net/v1/sandbox/tenants` with `{"name":"your-pilot"}`. Store its key as `TMS_API_KEY` using the hosting secret UI.
2. Set `APP_MODE=sandbox`, a random `OPS_TOKEN` of at least 24 characters, and `DB_PATH` inside an encrypted persistent volume.
3. Set `ENABLE_EVAL=true` on the evaluation deployment. Keep it false for ordinary use. The supplied evaluator provides its own key through the start hook; that key stays in process memory, not source, prompts, logs or the database.
4. If using a model, set `LLM_API_KEY`, `LLM_MODEL` and optionally an approved HTTPS `LLM_BASE_URL`. Without a key/model the UI and health endpoint explicitly say deterministic baseline. Model output cannot bypass confirmation or policy.
5. Set actual channel/model unit costs if reporting ₹/rescue. Zero/unset is shown as **not configured**, not “free”.
6. Run `python scripts/live_smoke.py` from a network-enabled environment. It creates its own disposable tenant and verifies exact hooks, a confirmed write, same-key replay and opt-out. Do not substitute the offline test result for this check.

## Hosting

The included Docker image uses Gunicorn with **one worker and eight threads**.
Bind the platform's `PORT`. Use one replica and mount `/var/data`; no raw TMS
credentials or API payloads are logged. Access logs are disabled because URLs can
contain chat capability tokens. Terminate TLS at the host/reverse proxy. Secure
cookies in sandbox mode require HTTPS in the browser.

`render.yaml` is a ready-to-review Blueprint for a **paid** web service with a 1 GB
persistent disk. Creating it incurs hosting charges; it is not a free deployment.
Persistent disks are encrypted at rest on Render. Review the provider's current
price before creating the service. Do not use an ephemeral free filesystem for
the write ledger and claim restart-safe operation.

Docker Compose binds to loopback and mounts a named volume. It requires OPS_TOKEN.
For an existing VPS, run the same image behind HTTPS and attach an encrypted,
backed-up volume. Do not expose `run.py` as a public production server.

Sources: [Gunicorn release](https://pypi.org/project/gunicorn/27.0.1/),
[Render disks](https://render.com/docs/disks),
[Render Docker](https://render.com/docs/docker),
[Blueprint reference](https://render.com/docs/blueprint-spec).

## Incident procedures

**Pending/uncertain write:** inspect the operation ID, action and safe error code.
Do not delete the row, generate a new ID or reset the database. Rebind the original
tenant key after process restart if it came from an eval hook; restarting a
conversation with the same AWB/key does this. A configured TMS_API_KEY rebinds at
startup. Pending opt-out retries must continue even though the chat is suppressed.

**Human takeover:** wait for any current synchronous turn to finish, then acquire
takeover. Pending writes stop dispatching while human mode is active. Resume only
after reviewing the ledger; a prior remote mutation might already have succeeded.
The operator can send messages, but does not get an unrestricted raw TMS editor.

**Provider rejection:** 4xx (other than retryable throttling/timeouts) becomes a
blocked operation and human task. Confirm the upstream state before a corrective
action. This version deliberately has no “force retry with a new key” button.

**STOP:** suppress new automated messages immediately. The upstream opt-out may be
pending; the UI acknowledgement means local messaging is stopped, not that an
unverified remote response succeeded. A previously accepted delivery instruction
is not reversed by STOP. Uncertain prior intents are marked for review.

**Backup/recovery:** snapshot the SQLite database using SQLite's backup API,
including write-intent history. Test restoration to a separate instance while
dispatch is disabled. Never run two live instances from the same ledger snapshot.

## Known pilot boundaries

- Web chat enqueues messages; no real WhatsApp outbound provider, SMS, voice or read receipts.
- Samples are calibration data. Unseen-language robustness and LLM behavior need separate evaluation.
- PII remains in the private database. Encrypt the volume, restrict access and set a retention policy before real customer data. This code does not implement field-level encryption or automatic retention deletion.
- Ops has a shared pilot token, not enterprise RBAC. Customer links are bearer capabilities without identity verification or expiry.
- Eval keys are deliberately memory-only; pending eval work requires key rebind after restart.
- One process/replica only. No horizontal scaling or multi-brand authorization isolation is claimed.
- Date windows use IST. Slot hours and holiday calendars beyond Sundays are not specified; do not invent them.
- The core live contract passed on 22 December 2026; see [verification evidence](verification.md). Rerun it before submission. The probe verifies immediate same-key replay, not the provider's long-term idempotency retention window.
