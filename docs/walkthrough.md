# Evaluator walkthrough and ops conversation

## Six-minute demo

1. Open the console. Call out whether it is **simulator** or **TMS sandbox** and whether the classifier is rules-only or LLM-assisted. Never present seeded records as live customer traffic.
2. Choose an unreachable shipment, open customer chat, send a valid date + slot, then YES. Show the confirmation and the single successful re-attempt in TMS writes.
3. Use an address issue in Tamil: provide a malformed pincode, correct it, then confirm. Show validation before mutation and the event trail.
4. Trigger the lost-response regression test. Explain why the first write may already have succeeded and why the same persisted key is reused after restart.
5. Take over a chat. Show automated replies pause, send an operator message, then send STOP from the customer. Show opt-out overrides takeover and prevents reminders.
6. Explain metrics: scheduled rescues are not completed deliveries; the RTO rate remains unavailable until delivery cohorts mature. Open the sample eval report and its limitations.

## Role-play: explaining a wrong reschedule to Ritu

“We scheduled this shipment for the wrong slot. I own the investigation. I have paused automated changes for this conversation and assigned it to the desk. The ledger shows what the customer confirmed, what we sent, which operation ID the TMS accepted, and when. I will check that against the courier’s current run before requesting another change. I will not repeatedly reschedule it to see whether that fixes the problem.

“If the customer confirmed morning and we sent evening, this is our extraction or state-management defect. If we sent morning and the courier app displays evening, I’ll reconcile with Karan using the accepted operation ID. We will correct it through the agreed TMS procedure, notify the customer only after the outcome is verified, add this exact failure as a regression, and inspect other shipments with the same trigger. I will report affected shipments and courier impact, not just that the code is fixed.”

Two concrete investigations: a correction message replaced the slot but an old proposal was applied; or the first request succeeded, its response was lost and a vendor retried with a fresh key. This project prevents the latter by retaining the persisted ID.

## Scope decisions to defend

**Web chat before WhatsApp/voice:** establishes the full recover → confirm → write → audit loop without waiting for template approval and a phone number. It does not prove 30-minute real-world reach. Before launch, integrate approved outbound templates and delivery receipts.

**Bounded intent extraction before autonomous tool use:** action schemas and confirmation own writes. The optional model gets a restricted privacy projection and cannot invent discounts or invoke the TMS. This reduces coverage; measure unknowns and review Tamil/Hinglish with fluent reviewers.

**Single-instance persistence before distributed infrastructure:** one durable volume is suitable for a small pilot. Multiple replicas would violate process-lock assumptions. Do not claim production scale for 2,000 brands.

## Week-one dashboard

| Question | Measure and decision |
|---|---|
| Are we timely? | NDR-to-first-message p50/p95 and percent under 30 minutes; distinguish backfill |
| Are customers actually reached? | Provider delivery/read receipts, reply rate and language preference corrections |
| Are changes correct? | Intent/action accuracy, false reschedules, duplicate writes, opt-out leakage; review every incident |
| Is the queue healthy? | Oldest pending write, 429/5xx, retry count, human backlog and unresolved age |
| Are we recovering deliveries? | Mature re-attempt delivery success and RTO, segmented and compared with holdout |
| Is it economical? | Actual model/channel/voice spend plus ops handling cost per verified rescue |

Client targets are RTO <24%, re-attempt success >70%, median resolution <2h. They are not results. Stop expansion on opt-out leakage, unsafe write-backs or duplicate courier instructions; investigate before optimising reply rate.
