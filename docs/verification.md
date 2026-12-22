# Verification record

Verified on 22 December 2026. Public source: [sjc210142-alt/dellivery-ndr-rescue](https://github.com/sjc210142-alt/dellivery-ndr-rescue).

## Automated evidence

[GitHub Actions run 2](https://github.com/sjc210142-alt/dellivery-ndr-rescue/actions/runs/51078966808) passed both jobs at source commit `f819f7cbec4e74ff9dfee337dd21a62ab008c021`:

- Regression: 62 tests, deployment dependency installation, JavaScript syntax, Python compilation and Docker image build.
- Live contract: a fresh disposable TMS sandbox tenant; exact conversation start hook; confirmed re-attempt through the message hook; replay of the persisted operation key without an additional TMS timeline entry; accepted STOP opt-out write.

The live job publishes `live-contract-report` and prints only safe check names. It does not print credentials or raw shipment data. Simulated tests separately inject lost successful responses and verify restart recovery; the live run did not deliberately force a lost response.

The supplied conversation replay scored 300/300 with action and field checks. This is a calibration/regression set used during development, not a held-out result. The optional LLM classifier was disabled and remains unverified against a live model.

## Local browser checks

Used the running Python server at `http://127.0.0.1:8080`, not the earlier read-only fixture:

1. Selected `DEMO1001`, opened its chat, sent `Tomorrow morning`, and received a confirmation proposal stating that nothing had changed.
2. Sent `Yes, correct`; the customer received the accepted 23 December morning slot. Ops showed one successful re-attempt operation and one scheduled rescue.
3. Filtered the queue to Resolved and verified one matching shipment.
4. Took over the Tamil `DEMO1002` conversation. The customer view showed an operations teammate handling the chat.
5. Sent STOP. The customer received a Tamil acknowledgement, the composer became disabled, and ops showed one successful opt-out write.

The database persists across restarts, so old synthetic conversations retain their original timestamps. Their resolution duration includes time while the demo was stopped; it is not a measured production SLA.

## Remaining boundaries

No public backend URL has been deployed and no paid hosting was created. The paid Render blueprint is optional. Real customer recovery, delivery success, real channel costs, live LLM behavior and voice calls are not claimed. Live address/pincode and payment-mode probes should be added before expanding the pilot; their current coverage is through offline integration tests.
