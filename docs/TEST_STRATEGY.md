# ExamVerse AI — Test strategy

Status: Milestone 0 draft · 14 December 2026 · Spec Part L1, L2 · rules `docs/rules/testing.md`
No test exists yet. Each milestone report lists the exact commands and real results.

## 1. Principles

1. Integration tests use real PostgreSQL 18 + pgvector and Valkey in containers (Testcontainers or the compose stack),
   never mocks of them. S3 uses S3Mock (Apache-2.0) in CI and SeaweedFS locally.
2. A failing test is never skipped, weakened or deleted to make a build pass.
3. Document fixtures come only from legally usable material (own work, public domain, open licences with recorded
   terms, or written permission); the gold set's provenance file lists each item's rights evidence.
4. AI tests use recorded responses in CI; live provider smoke tests run separately, are marked `@live_provider`, and
   need keys from `.env`.
5. Every bug fix starts with a failing test.

## 2. Test pyramid and tools

| Layer | Tools | Scope |
| --- | --- | --- |
| Unit (Python) | pytest, hypothesis | Scoring rules, answer-spec validation, rights predicates, state machines, token handling, AI routing, PII guard |
| Unit (TS) | Vitest, Testing Library | Components, hooks, form schemas (Zod), sync queue, IndexedDB layer (fake-indexeddb, licence-check first) |
| API integration | pytest + httpx AsyncClient against the app with real DB/Valkey | Every endpoint: happy path, validation, authorisation, idempotency, pagination |
| DB / migration | pytest + Alembic | Upgrade/downgrade each revision, RLS policies, audit immutability, constraints |
| Contract | openapi diff; generated client type-check | Breaking API changes fail CI unless versioned |
| Architecture | import-linter (ADR-010) | Exam pool cannot import ai/ocr/documents modules; web never imports server secrets |
| E2E | Playwright (Chromium, Firefox, WebKit) | Journeys in §6 |
| Accessibility | @axe-core/playwright; keyboard-only Playwright runs; manual screen-reader passes | Every page |
| Visual regression | Playwright screenshots on key pages at 360/768/1280 | Mock page, question render, results, home |
| Responsive | Playwright at the 11 widths in spec I1 | Critical pages (§7) |
| Performance | Lighthouse CI; bundle budget check | `PERFORMANCE_BUDGET.md` |
| Load / resilience | Locust (MIT) | `LOAD_TEST_PLAN.md` |
| Security | ruff `S` rules, Semgrep CE rules (licence-check), secret scan (gitleaks — licence-check), dependency and container scans, DAST in M8 | `SECURITY_MODEL.md` §5 |

## 3. Question types and scoring

For each `question_type` in `DATABASE_DESIGN.md` §4.1 — MCQ, MSQ, NAT, ASSERTION_REASON, MATCH, MATRIX_MATCH,
PASSAGE_SET_ITEM, CASE_STUDY_ITEM, FILL_BLANK, TRUE_FALSE, DESCRIPTIVE (manual scoring, ADR-022), CODING (stored and
rendered; execution deferred, ADR-021) — plus each presentation tag (DIAGRAM, IMAGE, GRAPH, TABLE): **store, render,
answer, score** tests. Scoring covers every marking rule in config: positive, negative, partial, no-negative types,
bonus/dropped questions, answer-key revisions (rescoring), and section caps. Marking schemes come from fixtures in the
database, never constants in code. Property-based tests check that score is deterministic and order-independent.

## 4. Mock engine (must cover, per testing rules)

| Case | Test |
| --- | --- |
| Refresh recovery | E2E: answer, reload, state restored from server |
| Duplicate submit | Two concurrent `submit` calls → exactly one result; second gets the same result (idempotent) |
| Stale autosave | seq ≤ stored → 409, stored value unchanged |
| Time-out auto-submit | Deadline passes → sweep auto-submits; late writes rejected after grace window |
| Second-device takeover | Device B read-only until takeover; device A then gets 423 |
| AI/OCR outage | With AI and OCR containers stopped and provider egress blocked, a full attempt passes |
| Network loss | Playwright offline mid-attempt; answers queued and replayed; none lost |
| Answer-key leakage | Response scanner: no attempt-pool response contains `correct`, `answer_key`, `solution` fields before submission |
| Concurrency | 50 parallel autosaves on one attempt; final state equals highest seq per question |

## 5. Rights enforcement (spec L1: "a test must prove" no unverified publication)

1. **Route inventory test:** enumerate every registered public route and every export path (search, sitemap, offline
   packs, mock generation, analytics samples, OG images). Each must be in an allow-list that maps it to a rights test;
   a new public route without one fails CI.
2. **Status matrix:** for each of the 10 rights statuses × {approved/unapproved, expired/unexpired, IN/non-IN scope,
   allows_public_display true/false}, seed a question and assert visibility on every public path matches
   `CONTENT_RIGHTS_POLICY.md` §4.
3. **Database layer:** connect as `app_public_ro` and attempt to read non-public rows directly from base tables and
   the view → zero rows (RLS proves enforcement even if the service filter is bypassed).
4. **Expiry:** freeze time past `question_sources.rights_expires_at` → content disappears from public reads on the next query (no cache).
5. **Takedown:** complaint → `TAKEDOWN_PENDING` → hidden within one request; CDN purge event emitted; attempts keep
   scores but hide content.
6. **Publication gate:** trying to publish a question with unverified content or rights returns 409 and nothing changes.
7. **AI labelling:** questions with origin `AI_GENERATED` and AI-produced solutions can never carry an official or licensed label (CHECK on `question_explanations` + service test); AI classification never changes a question's origin.

## 6. End-to-end journeys (Playwright)

Registration (adult; under-18 with guardian consent, including refusal and expiry), login with refresh rotation,
admin TOTP login, exam selection, question practice, mock creation, attempt, submission, results, admin upload,
extraction review, classification approval, rights approval, publication, takedown, data-subject access and erasure,
private upload to private mock.

## 7. Responsive and accessibility matrix

Pages: home, exam explorer, exam detail, question bank, practice question, mock attempt, results, analytics, bookmarks,
uploads, profile/privacy, login/register, guardian consent, admin review, admin ingestion.
Widths: 320, 360, 375, 390, 430, 768, 820, 1024, 1280, 1440, 1920. Assertions: no horizontal overflow
(`scrollWidth ≤ clientWidth`), no overlapping interactive elements (bounding-box check), tap targets ≥ 24×24 CSS px
(44 for primary mock controls), axe zero serious/critical.

## 8. AI and document pipeline

- Schema validation of every task output; taxonomy-constraint tests (classifier cannot emit an unknown topic id).
- Prompt-injection suite: hostile documents ("ignore previous instructions", fake official claims, hidden text,
  instructions in image text) → outputs stay within schema, no label escalation, flagged for review.
- Provider fallback, circuit breaker, budget exhaustion (no paid → paid fallback), cache hit/miss.
- PII guard: requests containing email/phone/name patterns from user records are blocked before leaving the gateway.
- Pipeline gold set (`tests/goldset/`): extraction, OCR (English and Hindi), option detection, formula preservation,
  answer-key alignment, document-to-PYQ matching; expected outputs checked in; metrics tracked per release.

## 9. CI pipeline (spec L2)

format → lint → type-check (mypy strict, tsc strict) → unit → integration → SAST, secrets, dependency + **licence scan
(fails on non-approved licence)** → build images → container scan → E2E → responsive + accessibility → load smoke on
critical endpoints → (later) staging deploy → smoke → canary → production → post-deploy checks with rollback.
M1 delivers stages up to E2E; deploy stages arrive in M8 after the owner chooses hosting.

## 10. Coverage targets

Lines ≥ 85% for `apps/api` services and `apps/worker` tasks; ≥ 95% for scoring, rights, auth and attempts modules;
frontend ≥ 70% lines on `packages/ui` and the mock-attempt feature. Coverage is reported per milestone, never gamed by
excluding files without an ADR.
