# ExamVerse AI — Progress

Last updated: 15 December 2026 · Branch: `milestone/1-foundation`

## Owner approvals (verbatim)

| Date | Message | Meaning recorded |
| --- | --- | --- |
| 14 Dec 2026 | "i approved all" | Milestone 0 approved; every default in Q1–Q11 accepted, including the **written approval for Q3** (ClamAV GPL-2.0 as a separate unmodified container, python-bidi LGPL via PaddleOCR, TableFormer weights CDLA-Permissive-2.0) |
| 15 Dec 2026 | "continue till all milestone are not complete" | Standing approval to run Milestones 1–8 back to back. Each milestone still ends with `/verify`, spec-auditor and `/milestone-report`, but work continues without waiting. Pushing, deploying, deleting data and legal decisions still need the owner |

## Current state

**Milestone 1 (Foundation) — in progress.** Backend done and committed (`0c8bc4b`): 93 tests (34 unit, 59
integration on real PostgreSQL 18.7), 90% branch coverage, ruff/mypy strict/import-linter clean. Web app, CI,
Compose and documentation updates in progress.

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

## Next

Finish Milestone 1 (web app, API client, CI, Compose, docs), then Milestones 2–8 under the standing approval.
Machine limits: no Docker/WSL (Q2 — owner action: install), repo still in OneDrive (Q7 — owner moves it between
sessions; OneDrive locked `.venv` once during M1).

## Open questions for the owner

| # | Question | Default if no answer |
| --- | --- | --- |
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
| R7 | Serwist + Turbopack integration unproven (M1 spike; fallback documented in PWA_OFFLINE_STRATEGY) |
