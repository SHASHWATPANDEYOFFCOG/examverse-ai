# ExamVerse AI — Progress

Last updated: 15 December 2026 · Branch: `milestone/1-foundation` (local; no remote configured)

## Owner approvals (verbatim)

| Date | Message | Meaning recorded |
| --- | --- | --- |
| 14 Dec 2026 | "i approved all" | Milestone 0 approved; every default in Q1–Q11 accepted, including the **written approval for Q3** (ClamAV GPL-2.0 as a separate unmodified container, python-bidi LGPL via PaddleOCR, TableFormer weights CDLA-Permissive-2.0) |
| 15 Dec 2026 | "continue till all milestone are not complete", then "continue till each of the milestons are not completed", "continue", "continue all other thing and live it" | Standing approval to run Milestones 1–8 back to back. Each milestone still ends with `/verify`, spec-auditor and `/milestone-report`, but work continues without waiting. Pushing, deploying, deleting data and legal decisions still need the owner |

## Current state

**Milestone 1 (Foundation) — complete on the local branch.** The report is `milestones/M1-REPORT.md`. Final checks
were run on 15 Dec 2026 after the last code change:

- Backend: 167 passed and 2 skipped (Valkey), with 91% branch coverage.
- Frontend unit tests: web 46, UI 19 and scripts 5, all passing.
- End-to-end: 83 passed, 0 failed and 7 skipped by design, at 360, 768 and 1280 px with axe.
- Static checks: ruff, mypy strict, import contracts, ESLint, Prettier and tsc are clean.
- Gates: budget, contrast, the licence gates, OpenAPI freshness, gitleaks and static compose validation all pass.

**Not run:** Docker Compose (no Docker, Q2), Valkey integration (no local Valkey), and CI on GitHub (no remote).

**Next:** Milestone 2 (catalogue and question bank), on branch `milestone/2-catalogue`, under the standing approval.

## Milestone 1 follow-ups (tracked, not done)

| Area | Follow-up |
| --- | --- |
| Auth | Recovery codes (admin-assisted TOTP reset exists); detection of older refresh generations and a user alert on reuse; lockout keyed on account + IP with unlock-by-email (targeted lockout is possible today) |
| Audit | Checkpointing and external anchoring of the hash chain (security L7); `app_exam` append path to the chain (DATABASE_DESIGN, decide in M5) |
| Infra | Pin container images by digest (security L9); image build and container scan in CI; run Compose once Docker exists; first CI run once a remote exists |
| API | Idempotency-Key on admin user actions and guardian verify (a retried verify adds a second `guardian_verifications` row); allowed-role **writes** in the authorisation matrix (GETs only today; writes are covered by functional tests); equalise forgot-password work for known and unknown addresses; ETag/If-Match on cacheable resources; `system_settings` endpoint; cursor pagination on the remaining bounded lists; `version` on consent withdrawal; `RateLimit-*` headers; idempotency-key purge job; feature-flag toggle UI |
| Web | Design review M8 (warn under-18s before submit: needs a public config read), M11 (say why buttons are disabled everywhere), M12 (one-off styles and arbitrary sizes), M13 (multi-line details field), M14 (header between 769 and 1023 px), LOW 1–11; the full 11-width responsive matrix (spec I1); Hindi for privacy, guardian and staff pages, plus a native-speaker review; `zod/mini` to cut bundle size |
| Process | The `milestone-report` skill says to stop after each report; the owner's standing approval overrides that until M8 |

## Machine notes

- About 5.8 GB of RAM, so run E2E and the backend suite one after the other, not together.
- OneDrive locks files: use `uv --link-mode=copy` and `ruff --no-cache`.
- `pnpm licences` is pnpm's own command; the licence gate is `pnpm licence-scan`.

## Done in Milestone 0

- Starter kit committed on `main` (spec, research, rules, agents, skills).
- Planning documents in `docs/`: PRD, SYSTEM_ARCHITECTURE, DATABASE_DESIGN (ER diagrams, migration plan),
  API_DOCUMENTATION, AI_GATEWAY, DOCUMENT_PIPELINE, CONTENT_RIGHTS_POLICY, PRIVACY_AND_DPDP, DESIGN_SYSTEM, WIREFRAMES,
  SECURITY_MODEL (+ `security/ASVS_5.0_L2_MAPPING.md`, 253 rows), NFR_REQUIREMENTS, PERFORMANCE_BUDGET,
  RELIABILITY_PLAN, PWA_OFFLINE_STRATEGY, TEST_STRATEGY, LOAD_TEST_PLAN, LOAD_TEST_RESULTS (empty), DEPENDENCY_REGISTER,
  ARCHITECTURE_DECISIONS (ADR-001–023), ROADMAP, DEPLOYMENT_OPTIONS, SCALABILITY_PLAN, DISASTER_RECOVERY,
  ACCESSIBILITY_GUIDELINES, DEPLOYMENT_GUIDE (skeleton), INCIDENT_RESPONSE.
- Research evidence: `research/dependency-verification-2026-12-14.md`, `research/hosting-prices-2026-12-14.md`.
- Checks actually run: WCAG contrast calculations for all colour tokens (results in DESIGN_SYSTEM); ASVS mapping
  generated from the official OWASP 5.0.0 JSON (253 L1+L2 requirements, every section mapped); OSV advisory query for
  101 npm/PyPI packages (zero advisories for latest versions).
- Repository skeleton with placeholder READMEs.
- `spec-auditor` run on all Milestone 0 documents (read-only). It found 22 cross-document inconsistencies and 5 gaps.
  All 22 inconsistencies were fixed, along with gaps 1–4: rights predicate for private mocks, delivery-time rights
  re-check function for the exam pool, private uploads made uploader-only, public exam analytics behind a default-off
  flag, and the cookie design. Gap 5 was fixed as well: ER diagrams for every module group, tablet wireframes, ASVS
  controls mapped per requirement (202 requirement-level rows plus N/A sections), and consistent retention values.
  Unverified tools named in the docs are listed in DEPENDENCY_REGISTER §8.1. The audit was not re-run after the fixes.

## Open questions for the owner

| # | Question | Default if no answer |
| --- | --- | --- |
| — | All Q1–Q11 defaults were approved on 14 Dec 2026 ("i approved all"); kept here for reference | — |
| Q1 | Launch with an **empty public question bank** until written permission/licences exist (GATE papers: IIT copyright notice is evidence, not clearance)? Public pages would show only own-work and licensed content | Yes — empty/own-work only |
| Q2 | Docker is not installed. Docker Desktop (licence terms for commercial use to check), Docker Engine in WSL2, or Podman? | Docker Engine in WSL2 |
| Q3 | Written approval needed for: ClamAV (GPL-2.0, separate unmodified container), python-bidi (LGPL, pulled by PaddleOCR), acknowledgement of TableFormer weights (CDLA-Permissive-2.0) | Not used until approved |
| Q4 | Hosting: Option A AWS Mumbai (~₹72.9k/month HA) or Option B DigitalOcean Bangalore (~₹66.1k HA; ~₹50k lean) — see DEPLOYMENT_OPTIONS | Option B lean for staging |
| Q5 | Guardian verification method for under-18s (DigiLocker recommended; alternatives in PRIVACY_AND_DPDP) — needs counsel | Minor registration disabled in production until decided |
| Q6 | Coding questions: store/render only (ADR-021), or plan a sandboxed runner later? | Store/render only |
| Q7 | Move the repository outside OneDrive before installing dependencies? | Recommend yes |
| Q8 | Approve the spec departures: PostgreSQL 18 + pgvector 1.0 (ADR-002), Python 3.13 (ADR-006), TS 6.0.3 pin (ADR-007), derived colour tokens (ADR-020), own-work rights mapping (ADR-016) | Proceed as proposed |
| Q9 | RPO ≤ 5 min / RTO ≤ 1 h acceptable (RELIABILITY_PLAN §2)? | Yes |
| Q10 | ASVS L2 asks for MFA for all users. Require TOTP only for SUPER_ADMIN/ADMIN and make it optional for students (accepted gap), or require it for all staff too? | Current design: TOTP required for SUPER_ADMIN/ADMIN, optional for everyone else |
| Q11 | Public exam analytics (topic counts, repetition statistics from privately processed GATE papers) stay off until counsel answers; OK? | Off |

## Risks being tracked

| ID | Risk |
| --- | --- |
| R1 | No public content at launch without permissions (Q1) |
| R2 | Guardian verification method unresolved (Q5) blocks minors in production |
| R3 | Provider terms: Gemini bars services likely used by under-18s (flagged off in prod, ADR-014) |
| R4 | Paddle pins Python ≤ 3.13 and an old OpenCV (ADR-006, ADR-017) |
| R5 | Managed providers may lag pgvector 1.0 (design uses ≥ 0.8 features only) |
| R6 | OCR/extraction accuracy on Hindi and maths unknown until the gold-set benchmark (M3) |
| R7 | ~~Serwist + Turbopack integration unproven~~ Closed in M1 (ADR-031) |
