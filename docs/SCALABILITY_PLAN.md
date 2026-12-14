# ExamVerse AI — Scalability plan

Status: Milestone 0 draft · 14 December 2026 · Spec Parts D, J3, L1
No capacity is promised. Each step below is taken only when a load test (`LOAD_TEST_PLAN.md`) shows the preceding
bottleneck, and the measurement is recorded in `LOAD_TEST_RESULTS.md`.

## 1. Stateless tiers

`web`, `api` and `exam` hold no session state (JWT + DB); scale horizontally behind the load balancer. The exam pool
scales independently and has priority on database connections.

## 2. Ordered scaling steps

| Step | Trigger (measured) | Action |
| --- | --- | --- |
| 1 | API CPU > 70% at stage | Add api/exam instances |
| 2 | DB connections saturated | Tune PgBouncer pools (transaction mode), separate exam pool size, lower per-instance pool |
| 3 | DB CPU/IO > 70% | Query and index review; vertical scale of the managed database |
| 4 | Read-heavy public traffic dominates | CDN caching of public rights-cleared pages (short TTL + purge on rights events); read replica for public/analytics reads (rights checks stay query-time) |
| 5 | `student_responses` / `attempt_events` very large | Declarative range partitioning by month on `attempt_events` and by `attempt_id` hash on `student_responses` (expand/contract migration) |
| 6 | Vector search latency | HNSW tuning (`ef_search`, iterative scan), halfvec already used; partial indexes per exam |
| 7 | Ingestion backlog | More worker-paddle/worker-docling replicas; GPU nodes only if benchmarks justify cost |
| 8 | Valkey memory/ops | Larger node or cluster mode; it is never durable state |

## 3. Data growth assumptions (design, not forecast)

Design tested against 500 k questions, 10 M student responses, 1 M attempts and 50 k documents; analytics read from
precomputed snapshots, not raw scans.

## 4. Scheduled-exam spikes

Scheduled mocks cause synchronised starts. Mitigations: staggered start window (configurable per mock), pre-warmed
question payload cache per mock, autosave jitter, and the spike run in the load plan.
