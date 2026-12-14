# Milestone 1 — Foundation: plan

Date: 14 December 2026 · Branch `milestone/1-foundation` · Spec Parts C, D, J1, J2, J5, K1, L2 · ROADMAP M1
Owner approval: "i approved all" (14 Dec 2026) — Milestone 0 approved and every default in PROGRESS Q1–Q11 accepted.

## Scope (what M1 delivers)

1. **Monorepo**: pnpm workspace (`apps/web`, `packages/ui`, `packages/api-client`), uv project (`apps/api`), root
   scripts for lint/type/test/build/licence scan.
2. **API skeleton** (`apps/api`, package `examverse_api`): settings with production guards, structured JSON logging with
   request ids and redaction, RFC 9457 errors, security headers, CSRF (double-submit + Origin), rate limiting
   (Valkey with in-process fallback), health endpoints, `API_ROLE=api|exam` app factory, OpenTelemetry tracing hook
   (exporter off unless configured), UUIDv7 ids.
3. **Identity module**: register with DOB (age band), email verification, login with lockout/backoff, ES256 access JWT,
   rotating refresh tokens with family reuse detection, logout, password forgot/reset, `/auth/me`, TOTP setup/confirm
   and mandatory TOTP for SUPER_ADMIN/ADMIN, RBAC dependency on every route, session list/revoke, admin user list,
   role grant/revoke, suspend.
4. **Consent and guardians**: privacy notices (versioned, en/hi), consent records (append-only), under-18 flow:
   guardian invite → guardian registers → verification through a pluggable `GuardianVerifier` (dev stub only;
   production method pending Q5, so minor registration is disabled in production by flag) → per-purpose decision →
   `ACTIVE_MINOR`; withdrawal; guardian home data; data-subject request intake (`/users/me/privacy-requests`).
5. **Platform module**: audit log with hash chain + DB immutability trigger, feature flags, system settings, outbox
   table, notifications (dev mailer writes to `notifications`; no external email provider in M1).
6. **Migrations**: Alembic (async, asyncpg) for schemas, roles/grants, identity, platform; seed roles, privacy notice v1
   drafts (clearly marked draft pending counsel), feature flags (Gemini off, minor registration off in production).
7. **Web skeleton** (`apps/web`): Next.js 16 App Router, design tokens from `packages/ui`, fonts (self-hosted),
   light/dark theme, en/hi strings, app shell; pages: home (honest pre-launch content, no fake numbers), login,
   register (DOB), verify email, forgot/reset password, guardian consent `/guardian/consent/[token]`, guardian home
   `/guardian`, dashboard overview (account state), `/dashboard/privacy` (consents, sessions, requests),
   admin overview, users and audit log; every page with loading/empty/error/disabled/offline states.
8. **Typed API client** generated from the API's OpenAPI document (`packages/api-client`).
9. **CI**: GitHub Actions workflow (format, lint, types, unit, integration with PostgreSQL service container,
   licence scans, secret scan, builds, Playwright smoke + axe). Not run on GitHub until the owner gives a remote.
10. **Docker Compose** for the local stack (PostgreSQL 18 + pgvector, Valkey, SeaweedFS, ClamAV, Caddy, api, exam, web).
11. **Tools**: `scripts/contrast.py`, `scripts/check_package.py`, licence-scan scripts with an allow-list.

## Deviations forced by this machine (recorded, not hidden)

| Issue | Effect | Handling |
| --- | --- | --- |
| No Docker and no WSL (needs admin + reboot by the owner) | Compose file cannot be run; testcontainers unusable | Integration tests run against **portable PostgreSQL 18.7** binaries (EDB zip, PostgreSQL licence) started by the test harness outside the repo. Compose file is written and statically validated only — reported as unverified |
| No Valkey build for Windows | Valkey-backed rate limiting cannot be integration-tested locally | Rate limiter has a Valkey backend and an in-process fallback (already in SYSTEM_ARCHITECTURE §6); unit tests cover both via a fake; Valkey integration tests run in CI only |
| pgvector not in the Windows binaries | `CREATE EXTENSION vector` impossible locally | `vector` extension moves from the M1 to the M4 migration (nothing uses it before M4); DATABASE_DESIGN §12 updated |
| Repo inside OneDrive (Q7 approved "move") | Moving the folder would break this session | Owner moves it between sessions; `node_modules`/`.venv` are excluded from git. Noted in PROGRESS |

## Exit tests (from ROADMAP)

Auth integration tests incl. refresh reuse → family revoked; role × endpoint authorisation matrix; under-18 flow
(blocked until consent, consent recorded, refusal) at API level and E2E; audit immutability as app role; migration
up/down/up; licence scan fails on a seeded GPL fixture; responsive (360/768/1280) + axe on shell pages; bundle budget
check wired.
