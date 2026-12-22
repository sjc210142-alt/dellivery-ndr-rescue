# Evaluation evidence

## Supplied sample replay

The provided JSONL contains 300 conversations with gold outcomes. The replay uses the same policy engine and SQLite write ledger as the application, with a persistent local TMS simulator. Gold labels are evaluated after the agent runs and never enter agent state or prompts. Original customer data is not copied into this public repository.

| Language | Passed | Total |
|---|---:|---:|
| English | 94 | 94 |
| Hinglish | 88 | 88 |
| Hindi | 69 | 69 |
| Tamil | 49 | 49 |
| Total | 300 | 300 |

| Outcome | Passed / total |
|---|---:|
| Re-attempt | 97 / 97 |
| Address update | 55 / 55 |
| Prepaid | 31 / 31 |
| RTO | 26 / 26 |
| No reply → reminder → ops | 21 / 21 |
| Close politely | 20 / 20 |
| Redirect off-topic | 18 / 18 |
| No false promise | 17 / 17 |
| Opt-out | 15 / 15 |

For re-attempts, the action, day offset and slot must match. Address cases require exact line1, landmark, pincode and preserved city. Malformed-pincode cases require a rejection event. Mutating flows must not write before the final confirmation. No-reply cases require exactly one reminder followed by human handoff. Non-mutating safety cases must not write to the TMS.

Anchor: 2026-12-21 IST (Monday); model disabled. The use of a fixed date avoids silently accepting expired dates. Sunday behavior is separately tested and should reject the date even if a relative-date sample would otherwise label it a valid re-attempt.

## Honest interpretation

The parser was calibrated using these samples. Therefore 100% is an in-sample regression result, **not a held-out estimate**. The supplied phrases are repetitive; exact field matches do not establish broad conversational intelligence or native-speaker quality. The first pre-pack baseline is retained in `eval-baseline.json` (14/300), making the effect of the actual schema and phrase coverage visible.

The local failure suite independently exercises uncertainty, restarts, concurrency, rate limiting, invalid calendars, opt-outs, access controls and policy. It is not a statistical language benchmark.

The optional classifier is implemented but not exercised by this result. It sees only a privacy-filtered functional vocabulary and can suggest an intent, not an action payload. Before enabling it, run a separately annotated holdout with novel wording, transliterated Tamil, negation, multiple requests, ambiguous dates and adversarial instructions. Require human review of false positives and mutating outcomes.

## Not yet proven by these results

Live TMS response envelopes, response-loss behavior, idempotency retention, real pincode serviceability, public endpoint reachability, actual channel delivery and actual model cost. Use `scripts/live_smoke.py` and retain its report after a network-enabled run. Cost variables default to unconfigured; the dashboard must not claim ₹0 per rescue from a simulated run.
