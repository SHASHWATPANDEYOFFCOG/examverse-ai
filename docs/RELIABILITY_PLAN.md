# ExamVerse AI — Reliability plan

Status: Milestone 0 draft · 14 December 2026 · Spec Parts J3, J4, L1 (chaos drills)
Failure modes and degradation behaviour per component: `SYSTEM_ARCHITECTURE.md` §6. Backups and restore:
`DISASTER_RECOVERY.md`.

## 1. SLOs and error budgets

| SLI | Definition | SLO | Window |
| --- | --- | --- | --- |
| Availability | Successful (non-5xx, < 5 s) requests / all requests on `web`, `api`, `exam`, excluding planned maintenance announced 48 h ahead | 99.9% | 30 days rolling |
| Autosave success | 2xx autosave responses / autosave requests that reached the exam pool (409/423 count as success — they are correct answers to stale writes) | 99.95% | 30 days |
| Submission success | Attempts reaching SUBMITTED or AUTO_SUBMITTED / attempts started and not abandoned | 99.99% | 30 days |
| Acknowledged answers lost | Count of 2xx autosaves not present in `student_responses` (nightly reconciliation against `attempt_events`) | 0 | always |
| Question load latency | p95 per NFR-P4 | ≤ 300 ms | 7 days |
| Ingestion freshness | Upload → extraction ready for review | p95 ≤ 30 min for ≤ 100-page PDFs | 7 days |

Error budget policy: when 50% of a monthly budget is spent, feature deploys to the affected service need a second
review; at 100% only reliability fixes ship until the budget recovers. Postmortems are blameless and written for any
SLO breach, any lost acknowledged answer, any rights exposure and any security incident (`INCIDENT_RESPONSE.md`).

## 2. RPO / RTO (proposal for owner approval)

| Data | RPO | RTO | Mechanism |
| --- | --- | --- | --- |
| PostgreSQL (all durable state) | ≤ 5 min | ≤ 1 h | Managed PITR (continuous WAL archiving) — window 7 days on DigitalOcean, up to 35 days on RDS (set to 14 days) — plus weekly logical dumps kept 8 weeks in a separate account |
| Object storage (originals, assets) | ≤ 24 h | ≤ 4 h | Versioned buckets + daily cross-region replication of the originals prefix |
| Valkey | Not durable by design | Minutes (empty restart) | Cache/broker only; outbox relays jobs again |
| Config and secrets | 0 | ≤ 1 h | In git (config) and the secrets manager (secrets) |

## 3. Resilience mechanisms

| Mechanism | Where | Setting (initial) |
| --- | --- | --- |
| Timeouts | Every outbound call | DB 5 s/2 s (exam), S3 10 s, AI 60 s (streaming idle 20 s), ClamAV 30 s, email 10 s |
| Retries | Idempotent calls only | 3 attempts, exponential backoff 200 ms × 2ⁿ with full jitter |
| Circuit breakers | AI providers, email, S3 | Open after 5 consecutive failures or 50% over 20 calls; half-open after 30 s |
| Bulkheads | api vs exam pools; Celery queues; DB pools | exam pool has its own PgBouncer pool and instances; worker concurrency capped per queue |
| Dead-letter queues | Celery | After max retries → `dlq.<queue>` + review in `/admin/ingestion` |
| Idempotency | All non-idempotent writes | `Idempotency-Key` stored 48 h (API_DOCUMENTATION §1) |
| Graceful shutdown | api/exam/worker | SIGTERM → stop accepting, finish in-flight (30 s), `acks_late` for tasks |
| Health endpoints | All services | `/health/live` (process), `/health/ready` (DB + required deps; exam readiness ignores AI/Valkey) |
| Client durability | Mock page | IndexedDB answer queue; replay until acknowledged; visible pending count |

## 4. Drills (executed in M8, repeated quarterly)

| ID | Drill | Procedure | Pass criteria |
| --- | --- | --- | --- |
| C1 | Kill an API/exam instance during a live mock load test | `docker kill` / terminate one instance at 50% of a 1,000-student run | No acknowledged answers lost; autosave error rate spike < 1% for < 30 s; all attempts submit |
| C2 | Kill a worker mid-OCR | Kill worker-paddle during a 100-page job | Job resumes from saved stage; original intact; no duplicate extracted questions |
| C3 | Stop Valkey during a live mock | Stop Valkey for 5 min | Autosave/submit unaffected; rate limiting falls back; outbox relays after restart |
| C4 | AI providers unavailable | Block egress to providers / invalid keys | Exams, browsing, practice unaffected; AI jobs queued or local; alerts fire |
| R1 | Restore the database | Restore staging from PITR to a timestamp into a new instance; run consistency checks | Within RTO; data up to RPO; row counts and checksums match; app passes smoke tests |
| R2 | Roll back a deployment | Deploy N+1 with an expand migration, then roll back app to N | N works against migrated schema; no errors in smoke tests |

Each drill produces a dated record in `docs/LOAD_TEST_RESULTS.md` (drill section) with commands and output.

## 5. Monitoring and alerts (M1 wiring, M8 tuning)

Alerts page on-call for: DB unavailable, exam-pool 5xx > 1% for 5 min, autosave p95 > 1 s for 10 min, failed
submissions > 0.1%, queue age > 15 min (ocr/extraction) or > 2 min (notifications), worker crash loop, storage
errors, AI spend at 80/100% of budget, rights sweep not run for 5 min, audit-chain verification failure.
