# Discovery note — Dellivery NDR Rescue
## Users and workflow
**Primary users:** end customers with a failed COD delivery; Dellivery operations agents handling NDR queues; brand operations managers monitoring recovery and RTO; TMS integration owners.
**Today:** a first delivery attempt fails (unreachable, address issue, customer denies ordering, refusal). TMS records an NDR. Operations staff manually call the customer, clarify intent/address/availability, coordinate a second attempt, and update the TMS. Work is repetitive, language-dependent and difficult to audit consistently.
**Proposed workflow:** ingest NDR by webhook or paginated polling; create a shipment-specific conversation; identify the failure reason; offer only allowed next actions; validate required fields; confirm customer intent; write the action to TMS with a stable idempotency key; append an auditable timeline; route unclear, abusive or exceptional cases to a human.
## Success metrics
- **RTO rate:** RTO-confirmed shipments / all NDR shipments, segmented by brand, reason and language.
- **Re-attempt success:** successful second deliveries / re-attempts scheduled.
- **Rescue rate:** NDR shipments with a confirmed non-RTO recovery outcome / all NDR shipments.
- **Contact rate:** unique NDR customers reached / NDR shipments eligible for contact.
- **Time to resolve:** median and p90 from NDR creation to confirmed outcome.
- **Safety:** opt-out compliance, duplicate TMS writes, incorrect address updates, escalations and complaint rate.
Week 1 baseline should compare a randomized or matched human-handled cohort against agent-assisted cohort, and report each metric by reason/language. Do not optimize contact volume at the expense of customer complaints.
## Pilot scope
**In scope:** four languages (English, Hindi, Hinglish, Tamil); reason-aware first message; reschedule, address correction with PIN serviceability check, prepaid request, refusal closure, STOP; one reminder; idempotent TMS writes; timeline; operations dashboard and takeover; retries, rate limits and pagination; evaluation harness.
**Out of scope:** payment collection, refunds/discounts, autonomous negotiation, changing seller policy, guaranteed delivery promises, voice calls without provider/consent, production WhatsApp delivery without approved channel credentials, arbitrary free-form address edits without customer confirmation.
## Risks and mitigations
- **Lost write response / duplicate write:** reuse deterministic idempotency key across retries; persist write intent and result; never mint a new key on retry.
- **TMS 429/5xx/outage:** rate limiter below published cap, Retry-After handling, exponential backoff with jitter, visible sync errors.
- **Wrong reschedule:** confirm date and slot, enforce today-to-three-days and no Sunday, echo confirmed choice.
- **Bad address:** require six-digit PIN and serviceability response; do not write if unserviceable.
- **Language ambiguity:** respond in detected/provided language; ask a clarification rather than infer an action.
- **Abuse / refusal:** politely close or escalate; no coercion.
- **PII leakage:** mask phone/email before model prompts and logs; restrict access to raw address to TMS write path; keep secrets server-side.
- **False commercial promises:** never promise refund, discount, compensation or guaranteed delivery.
- **Opt-out:** STOP is handled immediately and future recovery reminders are suppressed.
## Assumptions to validate at kickoff
Confirm TMS field names and webhook signature/authentication; clarify whether prepaid is a request or immediate mode change; confirm serviceability response schema; confirm local business hours and reminder consent; agree brand-level permitted actions and languages; define successful rescue with actual delivery scan rather than only scheduling.
