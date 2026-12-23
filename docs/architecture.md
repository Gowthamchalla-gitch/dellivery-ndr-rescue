# Architecture and operational decisions

1. TMS polling: `/api/sync` follows `next_page` until null. A webhook receiver can be added once the TMS webhook signature contract is confirmed.
2. API resilience: async HTTP client, request timeout, 28 RPM default, `Retry-After`, bounded exponential backoff + jitter, retry of network and 5xx failures.
3. Idempotency: deterministic SHA-256 of shipment + action + payload; durable write ledger; same key reused on retries. A pending ledger record after a lost response remains retryable with the same key.
4. Conversation state: persisted state machine, one conversation per active shipment, no action before required data and explicit customer confirmation.
5. Privacy: masking helper for prompt/log boundaries; no raw customer message content is written to application logs. Database stores chat history for authorized operations review.
6. Evaluation: the supplied pilot data is loaded by the harness; expected labels are used only when present in source data.
