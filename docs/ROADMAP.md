# ExamVerse AI — Roadmap

Status: Milestone 0 draft · 14 December 2026 · Spec Part M
Rule: one milestone at a time on branch `milestone/<n>-<name>`; each ends with `/verify`, `spec-auditor`,
`/milestone-report <n>`, then **stops for the owner's approval**. Exit criteria are met only by the tests named here
passing, with real output in the report. No dates are promised; order and scope are.

## Milestone 0 — Specification (this milestone)
Planning documents in `docs/`, ASVS mapping, dependency register with licence results, repository skeleton. No
application code. **Exit:** spec-auditor gaps fixed; owner approval ("Approved: start Milestone 1").

## Milestone 1 — Foundation
**Scope.** pnpm + uv monorepo; Docker Compose (PostgreSQL 18 + pgvector, Valkey, SeaweedFS, ClamAV if approved,
Caddy); FastAPI skeleton with `api`/`exam` roles, settings, problem+json errors, health endpoints, OpenTelemetry,
structured logs; Next.js 16 skeleton with design tokens, fonts, light/dark theme, i18n (en/hi), app shell; auth
(register, login, refresh rotation with reuse detection, logout, password reset, email verification, TOTP for admins);
RBAC with object-level checks; DOB at sign-up and guardian consent flow behind a pluggable verifier (dev stub,
production method pending Q5); consent records and privacy notice versions; audit log with hash chain; Alembic
migrations for identity, platform, consent; CI pipeline (format, lint, types, unit, integration, licence/secret/
dependency scans, build); `.env.example`; Serwist + Turbopack spike (R7); `scripts/contrast.py`.
**Exit / proving tests.** Auth integration tests incl. refresh reuse → family revoked; role × endpoint authorisation
matrix; under-18 E2E (blocked until consent, consent recorded, refusal); audit immutability as app role; migration
up/down; licence scan fails on a seeded GPL fixture; responsive + axe on shell pages at 360/768/1280; bundle budget
check wired.

## Milestone 2 — Catalogue and question bank
**Scope.** Exam categories, exams, patterns, sections, papers (year/paper/shift); syllabus versions and mappings;
coverage model and dashboard; question model for every type, versions, options, assets, passages, languages, topics,
source links, provenance; rendering (KaTeX server-side, images, tables, passages, Hindi); admin CRUD; rights module
base (sources, statuses, view + RLS) and rights-aware public read paths; exam explorer and question bank UI; seed of
clearly labelled demo data (`is_demo = true`).
**Exit.** Store/render tests for every question type; rights matrix + route inventory + `app_public_ro` RLS tests;
coverage computed only from verified records; responsive matrix on explorer/bank/question pages; LCP measured.

## Milestone 3 — Ingestion and rights engine
**Scope.** Upload security (limits, magic bytes, ClamAV, quarantine, sandboxed workers), PDF text + OCR (English and
Hindi), layout, formulas, question/option/answer extraction, answer-key alignment, provenance per page/region, review UI;
rights intake, permissions, licences, attributions, expiry sweep, copyright complaints and takedowns; gold set and
Docling vs PP-StructureV3 benchmark (ADR-017).
**Exit.** Upload abuse suite; pipeline gold-set metrics checked in; job resume after worker kill; takedown E2E;
publication gate test (unverified content cannot be published).

## Milestone 4 — AI gateway and similarity
**Scope.** Gateway with OpenAI (Responses API), Gemini (flagged off in prod), Ollama; routing from `ai_task_configs`;
budgets, metering, caching, circuit breakers; PII guard; classification with human review; BGE-M3 embeddings in
pgvector; MinHash + vector repetition detection and document-to-PYQ matching with distinct similarity categories;
solution engine (official/licensed/expert/AI origins) with deterministic checkers.
**Exit.** Recorded-response tests for each task; prompt-injection suite; budget exhaustion; fallback; live smoke test
with OpenAI dev key (marked); similarity category tests; AI-never-official test.

## Milestone 5 — Analytics
**Scope.** Historical, chapter-wise and repetition analytics from verified records only; completeness indicators and
warnings; precomputed snapshots; text alternatives for charts.
**Exit.** Analytics tests prove unverified records are excluded and completeness is shown; chart accessibility tests.

## Milestone 6 — Mock engine
**Scope.** Mock builder (official pattern and custom), attempt UI (desktop and redesigned mobile touch flow), timer,
palette, mark for review, autosave with IndexedDB queue, write token and takeover, idempotent submission, server
scoring for every type and marking rule, results, recovery, auto-submit sweep, exam pool deployment.
**Exit.** All mock-engine cases in `TEST_STRATEGY.md` §4; scoring tests for every rule; answer-key leakage scan;
AI/OCR-down full attempt; L-MOCK smoke load test; mock page JS budget met.

## Milestone 7 — Personalisation, generation, offline
**Scope.** AI practice-question generation with similarity scan and review; student analytics and weak-topic practice;
private uploads to private mocks (mode A, local models for minors); PWA install, offline packs, offline practice, sync.
**Exit.** Generated items never public without review; PWA offline Playwright suite; sync conflict tests; private
upload isolation tests.

## Milestone 8 — Hardening and launch readiness
**Scope.** Security testing incl. authenticated DAST; accessibility audit with screen readers; full responsive matrix on
three engines and real devices; load/stress/spike/soak; chaos drills C1–C4; restore drill R1; rollback drill R2;
monitoring and alerts; deployment to the chosen hosting; legal review checklist handed to the owner.
**Exit.** Spec M2 final acceptance criteria 1–19, each with a test or recorded evidence.
