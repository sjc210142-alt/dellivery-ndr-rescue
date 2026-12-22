# NDR Rescue — discovery and pilot scope

**Owner:** Forward deployed engineering · **Decision date:** 21 December 2026 · **Submission:** 27 December 2026. This note is deliberately limited to two printed pages (~650 words).

## People, evidence and the current workflow

Ritu owns last-mile outcomes and brand retention. Fatima leads the 40-person Gurugram NDR desk. Karan owns the TMS integration. Customers need a convenient way to correct a failed delivery; couriers need one accurate instruction on their next run. Brand operators need lower return costs without unauthorised promises.

Today the desk calls from a spreadsheet, reaches about 35% of customers, and often reaches them after return processing has begun. Approximately 18% of COD shipments fail their first attempt. Ritu separately reports a 31% pilot-brand RTO baseline: **the brief does not establish that these percentages have the same denominator**. Confirm cohorts and observation windows before reporting uplift.

Sources reviewed: `client_brief.md`, `kickoff_transcript.md`, 2,000 events and 300 labelled conversations from the supplied pack; current TMS root docs. The pack README points to an older sandbox hostname; the task's explicitly supplied `d2fx6o52qv8n2b.cloudfront.net` takes precedence. No customer names, phones or addresses are published in this repository.

Event mix: unreachable 757 (37.85%); address 462 (23.10%); future delivery 270 (13.50%); refusal 266 (13.30%); cash unavailable 245 (12.25%). Conversations: English 94, Hinglish 88, Hindi 69, Tamil 49. These are supplied examples, not representative live traffic evidence.

## Outcomes and measurement

Four-week client targets: RTO below 24%; successful delivery after re-attempt above 70%; median resolution below two hours. Contact SLA: first message within 30 minutes of NDR time. Finance expects an explanation above ₹10 per rescued shipment; avoided RTO freight is estimated at ₹150–200, not booked savings.

Define RTO as completed returns / mature eligible COD shipment cohort. Re-attempt success = delivered after re-attempt / mature re-attempt cohort. Count a scheduled rescue separately from a verified delivery. Measure contact attempted, channel delivery/read receipts when available, customer replies, confirmed writes, opt-outs, handoffs, duplicates, resolution p50/p95 and cost. Resolution is acceptance of the agreed outcome by the TMS; report refusals separately from rescues.

Week one: select two consented brands, establish a holdout or matched baseline, review every unsafe/uncertain write and a stratified sample of conversations, and publish metrics by reason, language and brand. Reconcile delivered/RTO statuses daily. Do not claim uplift until cohorts mature.

## Five-day scope and trade-offs

Ship polling → durable conversation → WhatsApp-style web chat → confirmed TMS action → ops timeline. Use one reminder after one hour, then ops after another unanswered hour (configurable pilot assumption). Accept dates today through three days ahead in IST, excluding Sundays. Verify pincode serviceability before proposing an address update. Retain the known city unless corrected. Confirm all mutations. Refusal permits RTO; abuse closes chat without cancelling the order. STOP suppresses locally immediately and persists an upstream opt-out intent.

Use a single process, threaded WSGI, SQLite on a persistent volume, stable idempotency keys and a durable outbox. This is a bounded pilot, not a 2,000-brand production platform. At 30 TMS requests/minute, 2,000 per-shipment reads take over 66 minutes before writes: an initial full backfill cannot satisfy the 30-minute contact SLA. Prioritise fresh events, agree a backfill window and negotiate richer event payloads/increased quota before rollout.

Non-scope: refunds, discounts, free delivery, payment processing, guaranteed courier arrival, automatic RTO for silence/abuse, voice calls and production WhatsApp onboarding. The TMS owns payment links; do not invent or log them.

## Risks and decisions to close

Lost write responses must replay the **same** operation ID; never manufacture a replacement write. Unknown codes, unserviceable addresses and non-retryable failures go to ops. No raw text reaches the optional LLM; only allowlisted functional words do. This sacrifices language coverage for an auditable privacy boundary. Review unknowns before expanding the lexicon.

Before launch verify live response envelopes, idempotency retention, opt-out scope across shipments, authentication, customer-channel delivery, rate-limit fairness and data retention. Require HTTPS and encrypted persistent storage. Keep the evaluator hooks gated to the test deployment. Sample-set scores are calibration results, not hidden-test or production accuracy.
