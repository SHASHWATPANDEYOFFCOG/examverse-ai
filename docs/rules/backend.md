# Backend rules

Applies to: `apps/api/**/*`, `apps/worker/**/*`.

- One package per module (spec Part D). Modules call each other through service interfaces, never each other's tables.
- Every endpoint: Pydantic validation, object-level authorisation, consistent error format (RFC 9457 problem details),
  cursor pagination for lists, allow-listed sort and filter fields.
- Non-idempotent writes accept an `Idempotency-Key` header. Updates use version columns for optimistic concurrency.
- Parameterised SQL only. No unbounded queries. Check new queries for N+1 and missing indexes.
- Long work (PDF, OCR, embeddings, AI, reports) runs in Celery tasks, never in a request. Tasks are idempotent,
  have timeouts, retries with backoff and jitter, and a dead-letter queue.
- Migrations are reversible or follow expand → migrate → contract. Never drop or rewrite data in one step.
- Never log passwords, tokens, API keys, document contents or unnecessary personal data. Use structured JSON logs
  with the request correlation id.
- AI calls go only through the AI gateway module. Business code never imports a vendor SDK.
- Mock delivery, autosave, submission and scoring must not import or call the AI gateway, OCR or similarity modules.
