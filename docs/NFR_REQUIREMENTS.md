# ExamVerse AI — Non-functional requirements

Status: Milestone 0 draft · 14 December 2026 · Spec Parts I, J, L
Every number here is a **target**. None has been measured yet. Each row names the test or evidence that will prove it
and the milestone in which that evidence is produced. Results go to `docs/LOAD_TEST_RESULTS.md` and the milestone
reports; a target that is not met is reported as not met.

## 1. Availability and durability (SLOs, spec J4)

| ID | Requirement | Target | Proven by | Milestone |
| --- | --- | --- | --- | --- |
| NFR-A1 | User-facing availability | 99.9% monthly (≈ 43 min error budget) | Uptime probes + SLO dashboard | M8 |
| NFR-A2 | Mock response persistence (acknowledged autosaves stored) | 99.95% of autosave requests succeed during supported operation | Load tests + autosave success metric | M6, M8 |
| NFR-A3 | Acknowledged answers lost | **Zero** during normal supported operation | Concurrency + chaos tests: every 2xx autosave is present after kill/restart | M6, M8 |
| NFR-A4 | RPO | ≤ 5 minutes | WAL archiving / managed PITR config + restore drill R1 | M8 |
| NFR-A5 | RTO | ≤ 1 hour | Timed restore drill R1 | M8 |
| NFR-A6 | Exam path independence | Live attempts work with every AI provider, OCR and Valkey down | Chaos drills C3, C4; import-linter contract | M6, M8 |

## 2. Performance (spec I4; details in `PERFORMANCE_BUDGET.md`)

| ID | Requirement | Target | Environment |
| --- | --- | --- | --- |
| NFR-P1 | LCP | ≤ 2.5 s p75 | Lighthouse CI, Moto G Power-class emulation, slow 4G profile |
| NFR-P2 | INP | ≤ 200 ms | Lab (Playwright trace) + field RUM when live |
| NFR-P3 | CLS | ≤ 0.1 | Lighthouse CI |
| NFR-P4 | Cached question load (API) | p95 ≤ 300 ms | Load test environment (`LOAD_TEST_PLAN.md` §2) |
| NFR-P5 | Autosave | p95 ≤ 500 ms | Same |
| NFR-P6 | Submit + score | p95 ≤ 2 s for a 65-question attempt | Same |
| NFR-P7 | JS on the mock page | ≤ 170 KB gzipped first load (see budget) | CI bundle check |
| NFR-P8 | Public list endpoints | p95 ≤ 400 ms, page size ≤ 50 | Load test |

## 3. Scalability

| ID | Requirement | Target |
| --- | --- | --- |
| NFR-S1 | Load test stages | 100, 500, 1,000, 5,000, 10,000 concurrent students — **test stages, not promised capacity** |
| NFR-S2 | Horizontal scaling | api, exam and web are stateless; adding instances increases throughput until the first measured bottleneck |
| NFR-S3 | Queue isolation | Ingestion/AI backlogs never increase exam latency beyond NFR-P5 (bulkhead test during load) |
| NFR-S4 | Data growth | Design for 10 M student responses and 500 k questions without schema change (partitioning plan in `SCALABILITY_PLAN.md`) |

## 4. Security and privacy

| ID | Requirement | Reference |
| --- | --- | --- |
| NFR-SEC1 | OWASP ASVS 5.0.0 Level 2 | `SECURITY_MODEL.md`, `security/ASVS_5.0_L2_MAPPING.md` |
| NFR-SEC2 | No secrets in client bundles, logs, errors, responses | CI bundle scan + log redaction tests |
| NFR-SEC3 | No student personal data to any LLM provider | PII guard tests, import contracts |
| NFR-SEC4 | Rights enforced on every public read path | Rights matrix tests (`TEST_STRATEGY.md` §5) |
| NFR-PRIV1 | DPDP: notice, consent, withdrawal, access, correction, erasure, grievance | `PRIVACY_AND_DPDP.md`; E2E tests |
| NFR-PRIV2 | Under-18: verified guardian consent before processing | E2E under-18 journey |
| NFR-PRIV3 | No tracking or behavioural monitoring of under-18s | Analytics config test: events dropped for `age_band = MINOR` |

## 5. Accessibility, compatibility, usability

| ID | Requirement |
| --- | --- |
| NFR-UX1 | WCAG 2.2 AA (`ACCESSIBILITY_GUIDELINES.md`); axe: zero serious/critical violations on every page |
| NFR-UX2 | Responsive at 320, 360, 375, 390, 430, 768, 820, 1024, 1280, 1440, 1920 px with no horizontal overflow |
| NFR-UX3 | Browsers: Android Chrome, iOS Safari, Chrome, Firefox, Edge, macOS Safari (latest two major versions) |
| NFR-UX4 | 200% zoom without loss of content or function |
| NFR-UX5 | English and Hindi UI; Devanagari renders correctly in questions, options and maths |
| NFR-UX6 | Every page has loading, empty, error, success, disabled and offline states |

## 6. Maintainability and operability

| ID | Requirement |
| --- | --- |
| NFR-M1 | TypeScript strict, mypy strict on `apps/api` and `apps/worker`; lint clean in CI |
| NFR-M2 | Test coverage: ≥ 85% lines on domain/services (scoring, rights, auth, attempts at 95%); coverage is reported, not gamed |
| NFR-M3 | Module boundaries enforced by import-linter (ADR-010) |
| NFR-M4 | Structured JSON logs with correlation id; OpenTelemetry traces across web → api → worker |
| NFR-M5 | Alerts for DB failure, latency, queue backlog, worker crash, error rate, storage, failed submissions, AI cost |
| NFR-M6 | Migrations backward compatible (expand → migrate → contract); every migration tested up and down in CI |
| NFR-M7 | Reproducible builds from lockfiles (`pnpm-lock.yaml`, `uv.lock`), images pinned by digest |

## 7. Cost

| ID | Requirement |
| --- | --- |
| NFR-C1 | AI spend in development ≤ ₹2,000/month, enforced by gateway budgets with alerts at 50/80/100% |
| NFR-C2 | Cost per processed document, per question and per mock tracked and shown on `/admin/ai` |
| NFR-C3 | Infrastructure cost options documented (`DEPLOYMENT_OPTIONS.md`); no service added without a cost line |
