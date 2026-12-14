# ExamVerse AI — System architecture

Status: Milestone 0 draft · 14 December 2026 · Spec Parts D, F3, G1, I2, J3, J5

## 1. Shape of the system

A **modular monolith** (one Python codebase, one database) with **separately deployed, separately scaled
processes**. No microservices or distributed transactions (spec Part D); module boundaries are enforced in code
so a module can be split out later if measured load justifies it.

```mermaid
flowchart LR
  subgraph Client
    B[Browser / installed PWA<br/>Service worker + IndexedDB]
  end
  subgraph Edge
    CDN[CDN<br/>static assets + public rights-cleared pages]
    RP[Reverse proxy / load balancer<br/>TLS, routing, rate limits]
  end
  subgraph App
    WEB[web: Next.js 16<br/>SSR / RSC]
    API[api pool: FastAPI<br/>all routes except /attempts]
    EXAM[exam pool: FastAPI<br/>attempts only]
  end
  subgraph Workers[Celery workers - one pool per queue]
    W1[ocr]
    W2[extraction]
    W3[ai]
    W4[embeddings]
    W5[similarity]
    W6[reports]
    W7[notifications]
    BEAT[beat scheduler<br/>expiry sweeps, retention]
  end
  subgraph Data
    PGB[PgBouncer]
    PG[(PostgreSQL 18 with pgvector<br/>only durable record)]
    VK[(Valkey<br/>cache, broker, rate limits, locks)]
    S3[(S3-compatible object storage<br/>private buckets)]
  end
  subgraph External
    AV[ClamAV container]
    LLM[OpenAI / Gemini flagged / Ollama]
    OBS[Sentry SaaS, OTel collector, Prometheus, Grafana]
    MAIL[Email provider]
  end
  B --> CDN --> RP
  RP -->|/ pages| WEB
  RP -->|/api/v1/*| API
  RP -->|/api/v1/attempts/*| EXAM
  WEB -->|server-side fetch with user cookies| RP
  API --> PGB --> PG
  EXAM -->|own pool, own limits| PGB
  API --> VK
  EXAM -. optional cache, never required .-> VK
  API -->|enqueue| VK
  Workers --> VK
  Workers --> PGB
  Workers --> S3
  API -->|signed URLs only| S3
  W2 -->|aioclamd over TCP| AV
  W3 --> LLM
  W7 --> MAIL
  App --> OBS
  Workers --> OBS
```

### Runtime components

| Component | Process | Scales on | Notes |
| --- | --- | --- | --- |
| `web` | Next.js 16 (Node) | CPU, request rate | Talks only to the API (through the reverse proxy, same origin). Never to the database, object storage keys or AI providers |
| `api` | Uvicorn + FastAPI, `API_ROLE=api` | CPU, p95 latency | Stateless. All modules except `/attempts/*` (served only by the exam pool) |
| `exam` | Same image, `API_ROLE=exam` | Concurrent attempts | Mounts only the attempt/submission routes. Own DB pool (separate PgBouncer pool user), own rate limits, statement timeout 2 s. Imports no AI, OCR, document or similarity module (enforced by an import-linter contract in CI) |
| `worker-<queue>` | Celery worker per queue | Queue depth | Separate pools: `ocr`, `extraction`, `ai`, `embeddings`, `similarity`, `reports`, `notifications`. Prefetch 1, `acks_late`, visibility timeout > task timeout. Two worker **images**: `worker-paddle` (PaddleOCR/PP-Structure/PP-FormulaNet; pins opencv-contrib 4.10) and `worker-docling` (Docling, embeddings; opencv-headless 5.x) because the two stacks install conflicting `cv2` packages (ADR-017) |
| `beat` | Celery beat (single instance) | — | Rights-expiry sweep (every minute), retention jobs, budget roll-ups, DLQ alerts |
| PostgreSQL | Managed or container | Vertical, then read replica | Only durable system of record. PgBouncer in transaction mode |
| Valkey | Container or managed | Memory | Never the only copy of anything important. Loss = cache miss + broker outage handled by fallbacks (§6) |
| Object storage | S3-compatible | — | Buckets: `ev-originals` (private, mode-partitioned prefixes), `ev-derived` (page images, crops; private), `ev-exports` (private, short TTL), `ev-public` (rights-cleared public assets, CDN origin) |
| ClamAV | Separate container, network service | — | GPL: called over its socket protocol, never linked |
| Reverse proxy | Caddy (dev/VPS) or cloud LB | — | TLS, HSTS, path routing, coarse IP rate limits, request size limits |

**Same-origin design.** The browser sees one origin (`https://examverse.<tld>`). `/api/v1/*` is routed by the proxy
to the API pools. This keeps auth cookies first-party (`__Host-` prefix, `SameSite=Lax`) and avoids CORS for the
app. Next.js server components call the API through the internal network address, forwarding the user's cookies
and correlation id.

## 2. Modules and boundaries

Python package layout (`apps/api/src/examverse/`). Each module has `api.py` (routers), `service.py` (the only
public interface for other modules), `schemas.py` (Pydantic), `models.py` (SQLAlchemy, private to the module),
`repository.py` (queries), `tasks.py` (Celery tasks, if any), `tests/`.

| Module (package) | Owns tables (DATABASE_DESIGN) | Depends on (through `service.py` only) |
| --- | --- | --- |
| `identity` | users, roles, user_roles, user_sessions, user_devices, guardians, guardian_verifications, consent_records, privacy_notices, data_subject_requests | platform |
| `catalogue` | exam_categories, exams, exam_patterns, exam_sections, question_papers, exam_coverage | syllabus, platform |
| `syllabus` | syllabus_versions, subjects, chapters, topics, subtopics, exam_syllabus_mappings, syllabus_node_mappings | platform |
| `questions` | questions, question_versions, question_options, question_answers, question_assets, question_languages, question_passages, question_topics, question_source_links, question_provenance | rights, syllabus, catalogue |
| `documents` | document_uploads, document_pages, document_extraction_jobs, document_extracted_questions, document_question_matches | rights, questions, classification, similarity, storage |
| `rights` | question_sources, content_licenses, content_permissions, content_attributions, book_licenses, copyright_complaints, takedown_requests, content_review_history | platform |
| `ai_gateway` | ai_providers, ai_provider_models, ai_task_configs, ai_usage_logs, ai_response_cache, ai_budgets | platform |
| `classification` | ai_classifications | ai_gateway, syllabus, questions, review |
| `similarity` | question_embeddings, question_minhash, question_similarities | ai_gateway (embed), questions, review |
| `solutions` | question_explanations, question_solution_versions, answer_key_versions | ai_gateway, questions, review |
| `generation` | ai_generation_jobs, ai_processing_jobs | ai_gateway, similarity, solutions, review |
| `review` | review_queue | platform |
| `mocks` | mock_tests, mock_sections, mock_questions | questions (published-snapshot API), rights |
| `attempts` | test_attempts, student_responses, attempt_events, idempotency_keys, attempt_results | mocks (read-only snapshot), platform; rights only through the SQL function `rights.question_is_displayable()` (no Python import). Includes results (`attempt_results`, `/results`). **Never** ai_gateway, documents, similarity, classification, generation |
| `analytics` | analytics_snapshots (materialised) | questions, similarity, attempts, catalogue (read services) |
| `workspace` | student_bookmarks, student_notes, student_progress, offline_packs | questions, mocks |
| `notifications` | notifications | identity |
| `admin` | — (composes other services) | all |
| `platform` | audit_logs, feature_flags, system_settings, outbox_events | — |
| `storage` (infrastructure) | — | S3 client wrapper, signed URLs |

Boundary rules, enforced in CI with `import-linter` contracts (ADR-010):

1. A module imports another module only via `examverse.<module>.service` (and its `schemas`).
2. No module imports another module's `models` or `repository`. Cross-module joins for read-heavy screens go
   through SQL views owned by the providing module (e.g. `questions.v_public_questions`).
3. `attempts` and the `exam` app entrypoint have a forbidden-import contract on `ai_gateway`, `documents`,
   `similarity`, `classification`, `generation`, and on any vendor AI SDK.
4. Only `ai_gateway.adapters.*` may import `openai`, `google.genai` or `ollama`.

**Cross-module events.** Writes that other modules react to (question published, rights changed, takedown,
attempt submitted) insert an `outbox_events` row in the same transaction; a relay task publishes them to Celery.
This gives at-least-once delivery without distributed transactions; consumers are idempotent by event id.

## 3. Key data flows

### 3.1 Public question read (rights-enforced)

```mermaid
sequenceDiagram
  participant B as Browser
  participant W as web (RSC)
  participant A as api
  participant P as PostgreSQL (role app_public_ro, RLS)
  B->>W: GET /exams/gate-cse (public exam page with sample published questions)
  W->>A: GET /api/v1/questions?exam=gate-cse&cursor=...
  A->>A: questions.service.list_public() — filter by allowed+unexpired rights, PUBLISHED
  A->>P: SELECT ... FROM questions.v_public_questions WHERE ... LIMIT 21
  Note over P: RLS policy on base tables repeats the rights check,<br/>so a missed filter in code still returns nothing
  P-->>A: rows
  A-->>W: page + next_cursor (no answer keys unless practice mode allows)
  W-->>B: HTML (CDN cache max 60 s, purged on rights events)
```

Defence in depth: (1) service-layer filter, (2) SQL view, (3) row-level security for the `app_public_ro` database
role used by all public read paths, (4) tests that seed every rights status and assert visibility on every public
endpoint. Details in CONTENT_RIGHTS_POLICY §5.

### 3.2 Document ingestion

```mermaid
flowchart LR
  U[Upload chunks] --> V[validate: size, MIME, magic bytes] --> S[malware scan] --> H[SHA-256 + duplicate check]
  H --> O[store original] --> R[rights intake] --> M[metadata] --> T[text layer or OCR per page]
  T --> L[layout, tables, figures] --> F[formulas to LaTeX] --> Q[question boundaries, options, answers]
  Q --> K[answer-key alignment] --> N[normalise] --> C[classify] --> E[embed + similarity]
  E --> RV[human review] --> RA[rights validation + publication approval]
```

Each arrow is a persisted stage transition on `document_extraction_jobs` (state machine in DOCUMENT_PIPELINE §3).
A failed stage retries with backoff; after max retries the job goes to `FAILED_AT_<stage>` and the dead-letter
queue, the original is kept, and an admin can resume from that stage.

### 3.3 Live mock attempt (no AI, no OCR)

```mermaid
sequenceDiagram
  participant C as Client (mock page)
  participant X as exam pool
  participant P as PostgreSQL
  C->>X: POST /attempts {mock_id} (Idempotency-Key)
  X->>P: INSERT test_attempts (deadline_at = now() + duration), write_token
  X-->>C: attempt state, server_now, deadline_at, write token (cookie), first question batch
  loop every answer change
    C->>X: PUT /attempts/{id}/responses/{qid} {answer, seq, client_ts} (Idempotency-Key; write token sent automatically as the `__Secure-ev_awt` cookie)
    X->>P: UPSERT student_responses WHERE seq > stored_seq (single statement)
    X-->>C: 200 ack {seq, server_now} or 409 {current} or 423 {taken over}
  end
  C->>X: POST /attempts/{id}/submit (Idempotency-Key)
  X->>P: UPDATE test_attempts SET status=SUBMITTED WHERE id=? AND status=IN_PROGRESS RETURNING
  X->>P: score from snapshot answer keys (same transaction) -> attempt_results
  X-->>C: 200 result id (retries return the same result)
```

The client timer only displays `deadline_at - server_now` corrected by measured clock offset. Auto-submit at
deadline is done by the client and also by a server sweep (`beat`, every 30 s, using `exam` code paths only) so an
abandoned attempt is always closed and scored.

### 3.4 AI task

Business module → `ai_gateway.service.run(task, input, schema)` → budget check → cache lookup (key: task,
provider, model, prompt version, input hash) → route by `ai_task_configs` → adapter call with timeout → schema
validation (Pydantic) → usage log → result. Always inside a Celery task on the `ai` queue, never in a request
(AI_GATEWAY).

## 4. Deployment topology

- **Development:** Docker Compose: `postgres` (`pgvector/pgvector:1.0.0-pg18`), `pgbouncer`, `valkey`, `s3`
  (SeaweedFS), `clamav`, `api`, `exam`, `worker-paddle`, `worker-docling`, `beat`, `web`, `caddy`, optional `ollama`,
  `otel-collector`. One command: `make up`. CI unit tests use Adobe S3Mock.
- **Production:** one of the two options in DEPLOYMENT_OPTIONS. Images are built once in CI and promoted
  staging → production. Separate accounts, data and keys for staging and production.

## 5. Cross-cutting concerns

| Concern | Design |
| --- | --- |
| Configuration | `pydantic-settings`; secrets from environment or a secrets manager; model ids, syllabi, marking schemes only in the database |
| Correlation | `X-Request-ID` generated at the proxy if absent; propagated to logs, traces, Celery headers, AI usage logs |
| Logging | Structured JSON (structlog). Deny-list processor strips `password`, `token`, `authorization`, `cookie`, `api_key`, document text fields, email/phone (hashed when needed for support) |
| Tracing/metrics | OpenTelemetry SDK (FastAPI, SQLAlchemy, Celery, httpx instrumentation) → OTel collector → Prometheus-format metrics + traces backend; Sentry SaaS for exceptions with PII scrubbing |
| Time | All timestamps `timestamptz` UTC; server time is authoritative for attempts |
| IDs | UUIDv7 generated in the application (time-ordered inserts) |
| Feature flags | `feature_flags` table, cached 30 s; in production Gemini needs both `ai_providers.production_allowed` (authoritative; DB CHECK requires `legal_review_ref`) and the kill-switch flag `ai.provider.gemini.enabled` (ADR-014) |
| i18n | `next-intl` for UI strings (en, hi); content languages from `question_languages`; `lang` attribute per content block |

## 6. Failure modes and degradation

| Failure | Detection | Behaviour | Proven by (TEST_STRATEGY) |
| --- | --- | --- | --- |
| All AI providers down | Circuit breaker open, health checks | AI jobs stay queued or use local model; browsing, practice, mocks, scoring unaffected | Chaos drill C4; exam-path import contract |
| AI budget exhausted | Budget check before call | No automatic switch to another paid provider: queue or local model; admin alerted at 50/80/100% | Gateway unit tests |
| OCR worker crash | Celery task lost/timeout, `acks_late` | Task redelivered; stage resumes from saved state; original untouched | Worker kill drill C2 |
| Valkey down | Connection errors, health check | Exam writes go straight to PostgreSQL (Valkey never on the write path). Rate limiting falls back to an in-process token bucket per instance with stricter limits; cache misses hit PostgreSQL through PgBouncer with a concurrency semaphore; new background jobs are written to `outbox_events` and relayed when the broker returns | Chaos drill C3 |
| PostgreSQL primary down | Health/readiness fail | Readiness fails, LB stops routing; managed failover (option A) or restore from PITR (option B); client keeps unacknowledged answers queued locally | Restore drill R1 |
| API instance dies | LB health check | Traffic moves to healthy instances; attempts are stateless server-side so any instance continues them | Chaos drill C1 |
| Client offline | `navigator.onLine`, failed fetch | Answers kept in IndexedDB queue; visible pending count; replay on reconnect/focus/open; server accepts within grace window | Playwright offline tests |
| Second device opens live attempt | Write-token mismatch | Second device read-only until explicit takeover; takeover rotates token; first device gets 423 and shows "continued on another device" | Mock engine tests |
| Bad deployment | Post-deploy health checks, error-rate alert | Roll back image; migrations are expand/contract so the previous version still works | Rollback drill R2 |
| Rights revoked/expired/takedown | Event or minute sweep | Content hidden from public paths immediately (query-time check); CDN purge; attempts keep scores, content hidden | Rights expiry tests |
| Storage outage | S3 errors | Uploads rejected with retryable error; public pages render without images and show alt text; ingestion paused | Integration test with emulator stopped |

## 7. Capacity and scaling path (to be validated by load tests, not promised)

1. Vertical PostgreSQL scaling and PgBouncer tuning.
2. Horizontal `api` and `exam` replicas (stateless).
3. Read replica for analytics and public reads once measured (analytics already reads from snapshots).
4. Partition `student_responses` and `attempt_events` by month only if benchmarks show the need (spec G1).
5. Split the `exam` pool onto dedicated nodes before any module extraction.

See NFR_REQUIREMENTS and LOAD_TEST_PLAN for the numbers that trigger each step.
