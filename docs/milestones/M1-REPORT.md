# Milestone 1 — Foundation: report

Date: 15 December 2026 · Branch `milestone/1-foundation` (local only, not pushed) · Plan: `M1_PLAN.md`

This milestone ran under the owner's standing approval ("continue till each of the milestons are not completed"):
Milestones 1–8 run back to back. Pushing, deploying, deleting data and legal decisions still need the owner.

## 1. Features implemented

| Area | Built | Deliberately not built in M1 |
| --- | --- | --- |
| Monorepo | pnpm workspace (`apps/web`, `packages/ui`, `packages/api-client`, `tests/e2e`), uv project `apps/api`, root scripts | Worker app (`apps/worker`, M3) |
| API core | Settings that fail closed in deployed environments, JSON logs with request ids and route templates only, RFC 9457 errors, security headers, signed double-submit CSRF plus Origin check, rate limits (Valkey with in-process fallback, per IP, per account and per user), health endpoints, `api` and `exam` app factories, tracing hook, UUIDv7 | `RateLimit-*` headers |
| Identity | Register with date of birth, email verification, login with lockout that reveals nothing, ES256 access JWT, rotating refresh tokens with reuse detection and a 20 s two-tab grace, logout with `Clear-Site-Data`, password forgot and reset, TOTP (mandatory for SUPER_ADMIN and ADMIN; setup needs the password), sessions list and revoke, admin users (role, suspend, TOTP reset; password and version required) | Recovery codes (admin-assisted reset instead), detection of older refresh generations, a user alert on reuse |
| Consent | Versioned notices (en/hi, marked as drafts pending counsel), append-only consent records, under-18 flow (invite → guardian signs in as the invited email → verification through a pluggable verifier, dev stub only → decision per purpose), withdrawal (Idempotency-Key), guardian home, privacy requests (intake) | A production guardian verification method (Q5; minor registration is off in production by flag), fulfilment of privacy requests (manual until the reports worker) |
| Platform | Audit log with hash chain and immutability trigger, chain verification, feature flags (versioned updates, Gemini protected), idempotency keys, notifications through the dev mailer | System-settings endpoint, idempotency purge job, external email provider |
| Web | Next.js 16 app: home, sign in, register, verify email, forgot and reset password, dashboard, privacy dashboard, security, guardian home, guardian consent, admin overview, users and audit. Light and dark themes, English and Hindi strings, per-route titles, offline banner and offline query states, confirmation dialogs, a service worker (static assets and offline page only) | Web app manifest and install prompt (M7), Hindi translation of the privacy, guardian and staff pages (English-only, marked `lang="en"`) |
| Typed client | `packages/api-client` generated from the API's OpenAPI document; CI checks it is fresh | — |
| CI | GitHub Actions: format, lint, types, unit, integration (PostgreSQL service), licence gates, gitleaks (checksum pinned), pip-audit, pnpm audit, build, bundle budget, E2E | Not run on GitHub: no remote yet |
| Compose | PostgreSQL 18, Valkey, SeaweedFS, ClamAV, migrate, api, exam, web, Caddy | Not run: no Docker on this machine (Q2) |

## 2. Architecture decisions

ADR-024 to ADR-038 in `docs/ARCHITECTURE_DECISIONS.md` were added in M1:

- ADR-027: JavaScript budgets set from measurement.
- ADR-028: no `next/image` optimisation.
- ADR-029: the E2E stack is owned by a Python script.
- ADR-030: logs carry route templates, never raw URLs or frame locals.
- ADR-031: Serwist service worker under Turbopack (closed risk R7).
- ADR-032: native `<dialog>` rather than Radix AlertDialog, because of the CSP.
- ADR-033: refresh grace for concurrent tabs.
- ADR-034: lockout answers like a wrong password.
- ADR-035: deployed environments fail closed at start-up.
- ADR-036: staff changes need the password, the current version and a protected-target check.
- ADR-037: forms submit only after hydration.
- ADR-038: three locks on under-18 registration.

## 3. Files created or modified

| Module | Where |
| --- | --- |
| API | `apps/api/src/examverse_api/{core,health,identity,platform}/`, `main.py`, `app_exam.py`, `app_base.py`; tests in `apps/api/tests/{unit,integration}/`; scripts `e2e_stack.py`, `export_openapi.py`, `licence_scan.py`, `dev_keys.py` |
| Web | `apps/web/src/app/**` (16 pages and their title layouts), `src/components/` (shell, layout, forms, query-state, require-user, table-region, admin-shell, service-worker), `src/lib/` (api, i18n, messages, labels, page-title, safe-redirect, session), `src/sw/` |
| UI kit | `packages/ui/src/` (tokens.css, components, confirm-dialog, submit-button) and tests |
| Client | `packages/api-client/openapi.json`, `src/schema.d.ts` |
| Tests | `tests/e2e/specs/` (admin, auth, minor-guardian, public, pwa), `tests/e2e/lib/` |
| Infra and CI | `infra/compose/compose.yaml`, Dockerfiles, Caddyfile, `.github/workflows/ci.yml`, `scripts/` (e2e, licence scan, compose validation, contrast, package check, and their tests) |
| Docs | ADRs, API_DOCUMENTATION, SECURITY_MODEL, DATABASE_DESIGN, DEPENDENCY_REGISTER, DEPLOYMENT_GUIDE, PWA_OFFLINE_STRATEGY, PROGRESS, this report |

Commits on the branch after Milestone 0: `0c8bc4b` to `e2b6983` (13 commits), plus the report commit.

## 4. Database changes

- `0001_foundation`: schemas (identity, consent, platform, rights placeholders), roles and grants (`app_rw`, `app_exam`, `app_public_ro`, migration owner), identity tables, consent tables, audit log with hash chain and update/delete trigger, feature flags, system settings, outbox, notifications, seeds (roles, draft notices, flags).
- `0002_idempotency_keys`: `platform.idempotency_keys`.
- Both are reversible: `test_migration_down_and_up_again` runs down to base and up again.
- The `vector` extension moved to M4, because the Windows PostgreSQL binaries lack pgvector and nothing uses it before then.
- Open for M5: the exam role needs a way to append to the audit hash chain (DATABASE_DESIGN, `app_exam` row).

## 5. APIs

There are 37 paths under `/api/v1`, documented in `docs/API_DOCUMENTATION.md` and in the generated OpenAPI document. Changes made at the end of M1:

- Admin user actions take `{password, version, …}`.
- New `POST /admin/users/{id}/totp-reset`.
- `POST /auth/totp/setup` takes `{password}`.
- `POST /consent/withdraw` accepts Idempotency-Key.
- A locked account answers 401, like a wrong password.
- `/health/deps` is served by the API app only.
- `/dev/mailbox` needs an explicit opt-in.

## 6. Tests run (final run on 15 Dec 2026, after the last code change)

| Check | Command | Result |
| --- | --- | --- |
| Python format and lint | `ruff format --check`, `ruff check` (in `apps/api`) | 77 files formatted; all checks passed |
| Import contracts | `lint-imports` | 3 kept, 0 broken |
| Python types | `mypy` (strict) | no issues in 49 source files |
| Backend tests | `pytest --cov=examverse_api --cov-branch` (real PostgreSQL 18.7) | **167 passed, 2 skipped** (the Valkey tests; no local Valkey); branch coverage **91%** (measured at 164 tests) |
| Web format, lint, types | `pnpm format:check`, `pnpm lint`, `pnpm typecheck` | pass, 0 warnings |
| Web unit | `vitest` (apps/web) | 46 passed |
| UI kit unit | `vitest` (packages/ui) | 19 passed |
| Script tests | `pnpm test:scripts` | 5 passed |
| End-to-end | `pnpm e2e` (production build; the last web change was built and tested in the run before; widths 360, 768 and 1280; axe on every page visited) | **83 passed, 0 failed, 7 skipped** (4.1 min). The skips are deliberate: the admin enrolment flow and the two service-worker tests run at 1280 only, and the narrow-width admin test runs at 360 and 768 only |
| Bundle budget | `pnpm --filter @examverse/web budget` | passed |
| Contrast | `python scripts/contrast.py` | all pairs pass in both themes |
| Licence gates | `pnpm licence-scan`, `python scripts/licence_scan.py` | both passed |
| OpenAPI freshness | `export_openapi.py` then compare; `pnpm check-fresh` (api-client) | both fresh |
| Compose (static) | `node scripts/validate-compose.mjs` | passed. The stack itself was not run |
| Secrets | `gitleaks git` | no leaks in the full history |
| Dependency audits | `pip-audit` (hashed export), `pnpm audit --prod` | no known vulnerabilities (run on 15 Dec 2026 before the last commits; the lockfile change since then is one dev-only types package) |

The run before the final one failed 9 E2E tests: three new checks failing at each of the three widths. All three causes were real defects or a test measuring the wrong thing, and were fixed rather than skipped:

- **Nested page titles lost the site suffix.** Next resets the title template under a layout whose title is a plain string.
- **Cancelling a dialog did not return focus to its opener.** The dialog element was unmounted while still open.
- **The focus-ring test measured the wrong background.** It compared the ring with the control's own fill instead of the header behind it.

Mutation checks were run on the new protections, and each was caught by its test:

- the redirect dot-segment check;
- guardian access (3 tests);
- the admin protected-target and version checks;
- the refresh grace window;
- the three enumeration paths;
- the per-user limit;
- widening a route's roles;
- the compose healthcheck path and the Dockerfile flags;
- blocking the event loop while hashing;
- the offline query state;
- dialog close and focus return.

## 7. Performance and load

Not measured in this milestone. There is no load test yet; LOAD_TEST_PLAN targets M5/M6. JavaScript sizes per route are enforced by the bundle budget, and every route is within its limit.

## 8. Security and accessibility findings

The security reviewer found:

- H1: the environment defaulted to development.
- M1: an open redirect through dot segments.
- M2: the uvicorn access log.
- M3: guardian access.
- M4: TOTP setup without re-authentication, and no recovery path.
- M5: an ADMIN could change a SUPER_ADMIN.
- L1–L9.

**All H and M items are fixed and covered by tests** (ADR-033 to ADR-037). Open L items:

- L7: anchoring and checkpointing the audit chain.
- L9: pinning container images by digest.
- Recovery codes.
- Lockout keyed on account plus IP.

All four are in PROGRESS follow-ups.

The design reviewer found H1–H4, M1–M14 and LOW 1–11:

- **Fixed:**
  - H1–H4: confirmation dialogs, offline states, a visible header focus ring, and errors tied to fields.
  - M2: per-page titles.
  - M3, M6, M7: readable labels, distinct button names, the consent-box error.
  - M5: withdrawal offered only for consents actually given.
  - M9: guardian actions.
  - M10: table scroll regions.
  - The footer independence statement.
- **Open:** M8 (warn under-18s early; the client cannot know the server flag), M11–M14 and the LOW items. They are listed in PROGRESS.

axe reports no serious or critical violations on any page the E2E suite visits, in light and dark themes and in Hindi.

## 9. Dependencies added

Every dependency went through `/licence-check` and is recorded in `docs/DEPENDENCY_REGISTER.md` (116 rows marked PASS). Added at the end of M1:

| Dependency | Scope | Licence | Verdict |
| --- | --- | --- | --- |
| `@types/react-dom` 19.3.0 | dev | MIT | PASS |
| pip-audit 2.10.1 | CI tool | Apache-2.0 | PASS |
| gitleaks | CI tool | MIT | PASS; download checksum pinned |

`@radix-ui/react-alert-dialog` passed the licence check but was removed again, because it is incompatible with the CSP (ADR-032). Nothing that needs approval ships. ClamAV (GPL-2.0) is a separate, unmodified container under the owner's written approval (Q3).

## 10. Spec audit summary

The spec-auditor re-audited M1 at `e2b6983`. It ran the backend and unit suites itself: 164 passed, 2 skipped.

**Earlier findings:**

| Status | Findings |
| --- | --- |
| Closed | Healthcheck path, guardian access, two-tab refresh, enumeration (a small residual: forgot-password does more database work for a known address), doc contradictions |
| Partly closed | Exit tests (admin pages only at 1280 px; allowed-role writes not in the matrix); rule violations (Idempotency-Key not on admin writes or guardian verify; identity writing platform flag rows) |

**New gaps, and what was done:**

| Gap | Outcome |
| --- | --- |
| **1. Any ADMIN could open under-18 registration in production** | **Fixed** with three independent locks (ADR-038): the registration check, the flag-change check, and the protected flag. Each lock is mutation-checked. Flag writes now go through `platform.flags.change` |
| 2. Lockout timing misstated as 15 min | Fixed in ADR-034, SECURITY_MODEL and API_DOCUMENTATION: 30 s doubling up to 60 min, plus 10 per 15 min per submitted email |
| 3. PROGRESS stale | Already rewritten after the audit snapshot |
| 4. Admin pages not checked at 360 or 768 px | **Fixed.** The E2E stack seeds one pre-enrolled admin per narrow width. A new test checks `/admin`, `/admin/users` (with the dialog open) and `/admin/audit` for overflow and axe |
| 5. SECURITY_MODEL claimed digest-pinned images | Corrected: Dockerfile base images use floating tags; digest pinning is a follow-up |
| 6. Wrong test names in ADR-033 and ADR-034 | Corrected |
| 7. No ETag headers (the version travels in the body); no image build or scan in CI | Recorded as follow-ups |

**Requirement table (auditor):**

- **MET:** monorepo; API skeleton; authentication and RBAC; the data-subject request intake; audit chain and immutability; migrations down and up; Gemini flag; telemetry hook; web skeleton (16 pages); typed client; bundle budget wired; licence gate fails on a seeded GPL package.
- **Was PARTIAL, now fixed:** minor registration off in production; responsive and axe checks on shell pages.
- **PARTIAL by machine limits:** CI (not run on GitHub before this push) and Compose (statically validated only).

## 11. Known limitations and open risks

- **Not run on this machine.** Docker Compose, Valkey integration (2 tests skip) and CI on GitHub (no remote). These are the owner actions Q2 and "give a remote URL".
- **Repository location.** The repository is still inside OneDrive (Q7), which locked files several times.
- **Minors in production.** Minor registration is off until a guardian verification method is chosen with counsel (Q5, risk R2).
- **Missing account features.** There are no recovery codes, older refresh generations are not tracked and users get no reuse alert. Lockout can be used to pause a known account.
- **Partly translated.** Hindi covers public and student pages; privacy, guardian and staff pages are English-only.
- **Narrower test coverage than the full spec matrix.** Responsive checks run at 3 widths, not the full 11-width matrix in spec Part I1. The admin flow is tested at 1280 px only.

## 12. Remaining work and plan for Milestone 2

M1 follow-ups are tracked in PROGRESS. Milestone 2 (catalogue and question bank, spec Part M) starts next on
`milestone/2-catalogue`. It will cover:

- Exams, syllabi, subjects, chapters and topics.
- Question storage with versions, options and assets.
- The rights module, with `RIGHTS_UNKNOWN` as the default, enforced in queries and in the `app_public_ro` pool.
- Origin labels.
- Public browse pages, starting from an empty public bank (Q1).
- Demo data only where it is flagged and labelled as demo.

## 13. Running locally

Checked on this machine on 15 Dec 2026: the API was ready in 5 s, `/login` returned 200 with the title "Sign in ·
ExamVerse", and API calls were proxied through the web app.

```sh
# once
cd apps/api && py -3.13 -m uv sync --link-mode=copy && cd ../..
pnpm install && pnpm build

# terminal 1: throwaway PostgreSQL + migrated API on 127.0.0.1:8000, one seeded ADMIN account, dev mailbox on.
# Everything is deleted when it stops (Ctrl+C). Development and test only.
apps/api/.venv/Scripts/python apps/api/scripts/e2e_stack.py

# terminal 2: the web app on http://localhost:3000 (proxies /api/v1 to 127.0.0.1:8000)
pnpm --filter @examverse/web start

# checks
cd apps/api && .venv/Scripts/python -m pytest && cd ../..   # backend; starts its own throwaway PostgreSQL
pnpm test && pnpm lint && pnpm typecheck && pnpm licence-scan
pnpm e2e                                                  # builds, starts a throwaway stack, runs Playwright
```

Registration emails are not sent anywhere. In this mode they are read from `GET /api/v1/dev/mailbox?to=<address>`.

`pnpm --filter @examverse/web dev` (hot reload) has not been checked against this stack.

With Docker installed, `docker compose -f infra/compose/compose.yaml up --build` should start the full stack. It has not been run yet.
