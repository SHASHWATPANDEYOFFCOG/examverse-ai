# ExamVerse AI — Architecture decision records

Format: context → decision → consequences. Status: **Proposed** until the owner approves Milestone 0, then Accepted.
Versions were read from the official registry or repository on **14 December 2026** unless stated
(evidence: `docs/research/dependency-verification-2026-12-14.md`). Departures from the master spec are marked
**[spec departure]** and need the owner's approval.

---

## ADR-001 Modular monolith with a separate exam API pool
**Status:** Proposed · Spec D, G1, J3
**Context.** One small team; many modules; the live exam path must stay fast and keep working when AI/OCR fail.
**Decision.** One FastAPI codebase and one PostgreSQL database, organised as modules (spec Part D). The same image runs
with `API_ROLE=api` (everything except attempts) or `API_ROLE=exam` (only `/attempts` routes) behind the proxy; the exam
role has its own instances and PgBouncer pool. Celery workers run ingestion/AI/embeddings/similarity/reports/
notifications on separate queues.
**Consequences.** Simple deployment and transactions; bulkhead isolation for exams. Module boundaries must be enforced
by tooling (ADR-010), not convention.

## ADR-002 PostgreSQL 18 and pgvector 1.0.0 **[spec departure]**
**Status:** Proposed · Spec C, K1
**Context.** Spec says PostgreSQL 17+ with pgvector 0.8+. PG 18.7 is current and supported to Nov 2030, has native
`uuidv7()`, and is offered by AWS RDS and DigitalOcean managed databases. pgvector 1.0.0 is current
(image `pgvector/pgvector:1.0.0-pg18`) and changes defaults (iterative HNSW scan on by default).
**Decision.** Target PG 18 + pgvector 1.0.0 in development and CI. Use only features available in pgvector ≥ 0.8 in
schema and queries so a managed provider that lags (e.g. 0.8.x) still works; set iterative scan explicitly.
**Consequences.** Satisfies the spec minimum. Check managed provider versions before choosing hosting (Q4).

## ADR-003 Same-origin deployment, cookie sessions, ES256 access JWT + rotating refresh tokens
**Status:** Proposed · Spec J1
**Decision.** A reverse proxy (Caddy, licence to verify in M1) serves web and API on one origin. Access token: ES256
JWT, 10 min, in a `__Host-` HttpOnly Secure SameSite=Lax cookie. Refresh token: opaque, hashed, rotated on every use,
family revoked on reuse. CSRF: double-submit token + Origin/Sec-Fetch-Site check. Staff idle 30 min / absolute 12 h;
students idle 7 d / absolute 30 d. Details in `SECURITY_MODEL.md` §4.
**Consequences.** No tokens in JS-readable storage; no CORS surface. Native mobile apps (out of scope) would need a
different token flow later.

## ADR-004 UUIDv7 primary keys
**Status:** Proposed · Spec K1
**Decision.** `id uuid PRIMARY KEY DEFAULT uuidv7()` (PG 18). The application generates ids with `uuid-utils` 1.3.0
(BSD-3) because Python 3.13's stdlib has no `uuid7` (added in 3.14).
**Consequences.** Time-ordered inserts, ids known before insert (useful for idempotency and outbox).

## ADR-005 Rights enforcement in depth
**Status:** Proposed · Spec B, F2, docs/PROJECT_RULES.md
**Decision.** Public reads go through a service filter **and** a `v_public_questions` view **and** row-level security
for the `app_public_ro` database role, using `rights.source_allows_public()` / `questions.question_is_public()` evaluated
at query time (status in the four `*_VERIFIED`, `allows_public_display`, `'IN'` in scope, approved, unexpired). A
minute sweep and outbox events handle cache purges. A route-inventory test fails CI for any public route without a
rights test.
**Consequences.** A bug in one layer cannot expose RIGHTS_UNKNOWN content. Slight query cost; indexed predicates.

## ADR-006 Python 3.13 for all Python images
**Status:** Proposed · Spec C ("Python 3.12+")
**Context.** paddlepaddle publishes wheels only up to cp313; one interpreter keeps `uv.lock` simple.
**Decision.** Python 3.13 everywhere (local machine has 3.14.3; uv will install 3.13). Revisit when Paddle ships cp314
wheels; non-Paddle images may move to 3.14 earlier if needed.
**Consequences.** 3.13 is security-only from Oct 2026 and supported to Oct 2029.

## ADR-007 Monorepo tooling: pnpm + uv, Node 24 LTS, TypeScript 6.0.3 pinned
**Status:** Proposed · Owner defaults
**Decision.** pnpm 12.29.0 workspaces for `apps/web`, `packages/*`; uv 0.13.15 workspace for `apps/api`, `apps/worker`.
Node 24 LTS (Node 20 is EOL). TypeScript pinned to 6.0.3 because typescript-eslint 8.75 and eslint-config-next 16.5.1
require `<6.1` (TS 7.0.2 is latest).
**Consequences.** Revisit the TS pin when the lint toolchain supports 7.x.

## ADR-008 asyncpg as the PostgreSQL driver
**Status:** Proposed
**Context.** psycopg 3 is LGPL-3.0 (needs owner approval under the licence gate).
**Decision.** asyncpg 0.32.0 (Apache-2.0) with SQLAlchemy 2 async and Alembic's async template.
**Consequences.** No LGPL dependency; asyncpg prepared-statement caching must be disabled behind PgBouncer transaction
pooling (`statement_cache_size=0` or PgBouncer ≥ 1.21 prepared-statement support — verify in M1).

## ADR-009 Object storage: SeaweedFS (dev), S3Mock (CI), managed S3-compatible (prod)
**Status:** Proposed · docs/PROJECT_RULES.md bans MinIO
**Decision.** SeaweedFS 4.57 (Apache-2.0) as the local S3 emulator in Docker Compose; Adobe S3Mock 5.2.3 (Apache-2.0)
for fast CI tests; managed S3-compatible storage in production. LocalStack (archived Community edition, free plan
non-commercial) and Garage (AGPL) were not chosen.
**Consequences.** Code uses only the S3 API subset all three support (put/get/head/delete, multipart, presigned URLs).

## ADR-010 Module boundaries enforced with import-linter
**Status:** Proposed (licence to verify in M1)
**Decision.** import-linter contracts: the `attempts`/scoring modules and the exam app factory cannot import `ai`,
`documents`, `ocr`, `similarity` or any provider SDK; modules talk through service interfaces or outbox events;
`apps/web` cannot import server-only modules (`server-only` package + ESLint rule).
**Consequences.** CI fails on a forbidden import, which makes the "exam path never calls AI/OCR" rule mechanical.

## ADR-011 Valkey 9 for cache, rate limits and Celery broker
**Status:** Proposed · docs/PROJECT_RULES.md bans Redis 8
**Decision.** Valkey 9.2.2 (BSD-3). Never on the exam write path. Outbox table relays jobs if the broker is down.

## ADR-012 Mock engine concurrency model
**Status:** Proposed · Spec G1
**Decision.** `test_attempts.deadline_at` is server truth; `student_responses` PK (attempt_id, question_id) with
client `seq` (reject seq ≤ stored with 409) and `version`; write token per device (takeover rotates it, old device gets
423); submit is `UPDATE … WHERE status='IN_PROGRESS' RETURNING` inside one transaction with scoring; a sweep
auto-submits after deadline + grace. Autosave is acknowledged only after the PostgreSQL commit.
**Consequences.** Idempotent, race-free submission; no acknowledged answer depends on Valkey.

## ADR-013 Locust for load testing **[spec allows k6 or Locust]**
**Status:** Proposed
**Decision.** Locust 2.48.0 (MIT). k6 is AGPL-3.0 and would need written approval even as a dev tool.

## ADR-014 Gemini disabled in production behind a feature flag
**Status:** Proposed · docs/PROJECT_RULES.md, research `legal-and-compliance.md`
**Decision.** The Gemini adapter is built and tested in development. Two gates, both required in production:
(1) `ai_providers.production_allowed` for GEMINI — the authoritative gate, `false` by default, and a DB CHECK requires
`legal_review_ref` to set it; (2) the runtime kill-switch flag `ai.provider.gemini.enabled`. The gateway refuses Gemini
when `ENVIRONMENT=production` unless both are true; changes are SUPER_ADMIN-only and audited.

## ADR-015 Minors' private uploads processed only by local models
**Status:** Proposed · Spec J2, provider terms
**Decision.** Documents uploaded by users with `age_band = MINOR` (and any private mode-A upload unless the adult user
opts in) are processed only by local OCR/layout and Ollama models; the gateway refuses external providers for them.
**Consequences.** Lower quality for some minors' uploads; no student-owned content reaches third-party AI by default.

## ADR-016 ExamVerse original content uses `COMMERCIAL_LICENSE_VERIFIED` with `source_kind = EXAMVERSE_ORIGINAL`
**Status:** Proposed · Spec F2 **[interpretation]**
**Context.** The spec's rights statuses have no "own work" status.
**Decision.** Content written by staff or contractors under a work-for-hire / assignment agreement is recorded as a
`question_sources` row with `source_kind = 'EXAMVERSE_ORIGINAL'` and rights status `COMMERCIAL_LICENSE_VERIFIED`,
referencing the agreement. AI-generated originals additionally carry origin `AI_GENERATED` and need human review
(`CONTENT_RIGHTS_POLICY.md` §2).
**Consequences.** No new status; counsel to confirm (listed in counsel questions).

## ADR-017 Docling and PP-StructureV3 benchmarked; separate worker images
**Status:** Proposed · Spec C, F1
**Context.** Spec allows Docling or PP-StructureV3. paddlex pins `opencv-contrib-python==4.10.0.84`, which conflicts
with docling's `opencv-python-headless` 5.x.
**Decision.** Two worker images: `worker-docling` (pypdf, pypdfium2, Docling, Tesseract fallback) and `worker-paddle`
(PaddleOCR 3.x, PP-StructureV3, formula models), each on its own queue. In M3 both run on the gold set; the better one
per document class becomes the default by configuration, not code.
**Consequences.** Larger build matrix; clean dependency resolution.

## ADR-018 Fonts: Inter and Noto Sans Devanagari under OFL-1.1
**Status:** Proposed
**Decision.** Self-host both fonts (subsetted). OFL-1.1 is not on the literal allow-list but permits embedding and
redistribution with the licence text; the licence files ship in `/licences`.

## ADR-019 `idb` instead of Dexie for IndexedDB
**Status:** Proposed
**Decision.** idb 8.0.4 (ISC), a thin promise wrapper (~1 KB), keeps the mock page within its JS budget. Dexie 4.4.7
(Apache-2.0) passes the licence gate and is the fallback if query needs grow.

## ADR-020 Derived colour tokens to meet WCAG AA **[spec departure]**
**Status:** Proposed · Spec H
**Context.** Measured: spec text-muted on page 4.30:1, warning as text 3.01:1, saffron accent as text 2.43:1 — below
AA 4.5:1.
**Decision.** Keep the spec palette for fills and identity; add derived tokens for text: `text-muted-page` #5C6A7C
(4.97:1 on page), `warning-text` #8A5A12 (5.91:1), `accent-text` #7A4E0F (7.18:1). Details in `DESIGN_SYSTEM.md`.

## ADR-021 Coding-question execution deferred
**Status:** Proposed
**Decision.** CODING questions are stored, rendered and answered (text) but not executed or auto-scored until a
sandboxed runner is designed and approved (security and cost). Owner question Q6.

## ADR-022 Descriptive answers scored manually
**Status:** Proposed
**Decision.** DESCRIPTIVE answers are scored by a reviewer against a rubric; AI may suggest a score only as a labelled
draft in a later milestone with human confirmation. Results show "pending manual review" until scored.

## ADR-023 Security-library substitutions: nh3, aioclamd
**Status:** Proposed
**Decision.** nh3 0.3.8 (MIT) for HTML sanitisation (bleach is archived). aioclamd 1.1.0 (MIT) talks to an unmodified
ClamAV container over TCP (clamd/pyclamd are LGPL and abandoned). ClamAV itself is GPL-2.0 and **needs the owner's
written approval** as a separate unmodified service (Q3).

## ADR-024 Separate app factories so the exam path cannot import AI code
**Status:** Accepted (M1, 2026-12-15)
**Context.** The exam role must never import AI, OCR or similarity code (docs/PROJECT_RULES.md). With one `create_app`, the exam
process imported every router, and so every module those routers import.
**Decision.** `app_base.base_app()` holds the shared construction (logging, lifespan, CSRF dependency, error handlers,
request middleware). `main.create_app` builds the full API; `app_exam.create_exam_app` builds the exam pool from the
base and the health router only (M5 adds the attempts router). An import-linter contract forbids `app_exam` from
importing `main`, `openai`, `google`, `ollama` and `httpx`; a mutation test (adding `import httpx`) confirmed it breaks.
**Consequence.** Every new AI/OCR/similarity module is appended to the forbidden list when created (M3, M4).

## ADR-025 Nonce-based Content-Security-Policy in `proxy.ts`
**Status:** Accepted (M1) · checked against the Next.js 16.5.1 bundled guide (`node_modules/next/dist/docs`), 2026-12-15
**Decision.** `proxy.ts` (Next 16's replacement for `middleware.ts`) sets a per-request nonce and a strict CSP:
`script-src 'self' 'nonce-…' 'strict-dynamic'`, no `unsafe-inline` for scripts, `frame-ancestors 'none'`,
`connect-src 'self'` (the browser talks only to its own origin; `/api/v1` is rewritten to the API).
**Consequence.** Nonces force dynamic rendering for every page (no static HTML). Acceptable now (pages are personal
or small); revisit for the public question bank in M2 (options: hash-based CSP for static pages, or CDN caching of
the RSC payload). E2E asserts a fresh nonce per response.

## ADR-026 Response envelope and signed cursors
**Status:** Accepted (M1)
**Decision.** Success bodies are `{"data": …, "meta": {…}}` (`core/envelope.py`); errors stay RFC 9457 problem
documents. Lists use cursor pagination: the cursor is opaque, HMAC-signed and bound to a scope (endpoint + filters),
so clients cannot forge positions or reuse a cursor across endpoints.

## ADR-027 JavaScript budgets re-baselined from measurement **[budget change]**
**Status:** Accepted (M1, 2026-12-15) · supersedes the M0 estimates in `PERFORMANCE_BUDGET.md` §3
**Context.** First measurement (`apps/web/scripts/bundle-budget.mjs`, gzip level 9, Next 16.5.1 + React 19.3.1,
Turbopack production build): the framework runtime alone (Next root main files) is **130.3 KB**, above the M0 estimate
of 110 KB for framework + shell. Our shell (TanStack Query, API client, UI primitives, en+hi strings) adds 41.9 KB;
form pages (React Hook Form + Zod 4 + resolvers) add about 43 KB.
**Decision.**
- Shared budget is split: framework ≤ 135 KB (measured 130.3); framework + app shell ≤ 175 KB (measured 172.2).
- Content pages (home, privacy, verify-email, not-found) ≤ 180 KB; pages with forms (sign-in, register, password
  reset) ≤ 225 KB (measured ≤ 218.0). Dashboard ≤ 250 KB and admin ≤ 350 KB are unchanged.
- **Mock attempt page stays ≤ 170 KB.** This is now a design constraint for M5: the attempt route gets its own root
  layout without TanStack Query, React Hook Form or Zod (framework 130 KB + attempt UI, autosave queue and idb).
**Follow-up (tracked in PROGRESS).** Reduce form pages with `zod/mini` and send only the active locale's strings to the
client; lower these budgets to the new measurements once done.

## ADR-028 No next/image optimisation; sharp not installed
**Status:** Accepted (M1)
**Decision.** `images.unoptimized: true` and a pnpm override `sharp: "-"`. Nothing uses `next/image`; this removes the
`/_next/image` endpoint (attack surface) and keeps libvips (LGPL-3.0-or-later) out of the product, as with psycopg.
If image optimisation is needed later (question figures in M2), images are processed by our own pipeline into stored
variants, not on request.

## ADR-029 End-to-end stack owned by a Python script
**Status:** Accepted (M1)
**Context.** On Windows a parent cannot stop a child process gracefully, so a Playwright-managed API would leave the
temporary PostgreSQL cluster running (seen once during development).
**Decision.** `apps/api/scripts/e2e_stack.py` starts the temporary cluster, migrates it, serves the API with per-run
keys, seeds one ADMIN account and enables under-18 registration, then runs Playwright as its child and always stops
the cluster. The child receives no `EXAMVERSE_*` secrets. `rate_limit_multiplier` (validated to be 1 outside
development/test) lets many test accounts register from one IP.

## ADR-030 Logs and traces record route templates, never raw URLs or frame locals
**Status:** Accepted (M1)
**Context.** Writing the tracing hook exposed three leaks of the kind spec J5 forbids:
- The API access log wrote raw paths, so the guardian-consent token in `/consent/guardian/{token}` reached the logs.
- `structlog.processors.dict_tracebacks` shows frame locals by default, so any unhandled exception would have
  written passwords, tokens and request bodies.
- Caddy's JSON access log records the full URI, client IP, User-Agent and Referer.
**Decision.**
- API logs and spans use the matched route template (`/api/v1/consent/guardian/{token}`). Unmatched requests are
  logged as `(unmatched)`.
- Tracebacks are logged without locals. Exception messages are scrubbed of quoted key values (`Key (email)=(…)`),
  email addresses and long digit runs. The same scrubbing applies to span exception events.
- Tracing is off unless `OTEL_EXPORTER_OTLP_ENDPOINT` is set. Export runs on a background thread
  (BatchSpanProcessor), so it never blocks a request, including on the exam pool. Spans are sanitised at the export
  boundary: raw URL, query, client-address and user-agent attributes are replaced. Health probes are not traced.
- Caddy logs through a filter: token paths and query strings are redacted, IPs are masked to /16 (IPv4) and /32
  (IPv6), and User-Agent, Referer and Location are dropped. Checked with Caddy 2.11.9 on 15 Dec 2026.
- A failed `/auth/refresh` clears the access and refresh cookies but keeps the CSRF cookie. Deleting it raced
  in-flight writes from signed-out pages: email verification failed intermittently with 403 in E2E.
**Tests.** `tests/unit/test_telemetry.py` (spans and logs on routes carrying a token, an email, an IP and a user agent),
`test_exception_logs_have_no_frame_locals_and_scrub_quoted_values`, `test_failed_refresh_keeps_the_csrf_cookie`.

## ADR-031 Service worker: Serwist under Turbopack, static-only caching (closes risk R7)
**Status:** Accepted (M1)
**Context.** Next.js 16 builds with Turbopack; Serwist's `@serwist/next` plugin needs webpack. Serwist 9.6 ships
`@serwist/turbopack`, which bundles the worker with esbuild inside a force-static route handler (docs read
15 Dec 2026: serwist.pages.dev/docs/next/turbo).
**Decision.**
- `src/app/serwist/[path]/route.ts` builds `src/sw/sw.ts` at `next build` (41 precache entries, 1,297 KiB raw:
  hashed JS, CSS and woff2 fonts plus `/offline`). No source map is published.
- The worker caches only that precache. API requests, page navigations and RSC payloads are network-only, and
  offline documents fall back to `/offline`.
- Serwist's `defaultCache` is **not** used: it runtime-caches same-origin API responses, which PWA_OFFLINE_STRATEGY §2
  forbids.
- No `skipWaiting` or `clientsClaim`. A new version waits until every tab closes; the update prompt (never during
  an attempt) comes with M7.
- Registration is a 0.3 KB client component calling `navigator.serviceWorker.register`. `SerwistProvider` is not
  used, because the shared bundle has 2.6 KB of headroom.
- The CSP gains `worker-src 'self'` (with `'strict-dynamic'`, script-src alone would block the worker) and
  `manifest-src 'self'`.
- Logout's `Clear-Site-Data: "cache", "storage"` already removes the caches and unregisters the worker.
**Known limits.**
- The cached offline page keeps the language and theme in effect when the worker was installed.
- There is no web app manifest or install prompt yet (M7, which needs icons).
- The precache includes every route's chunks, admin pages included. Chunk names are hashed, so they cannot be
  filtered by route; revisit the size in M7.
**Tests.** `tests/e2e/specs/pwa.spec.ts`: both tests fail against a mutated worker (API cached, no fallback).


## ADR-032 Confirmation dialogs use the native `<dialog>`, not Radix AlertDialog
**Status:** Accepted (M1)
**Context.** The design review (H1) required a confirmation step before suspending, changing roles, withdrawing
consent and requesting erasure. `@radix-ui/react-alert-dialog` 1.2.4 passed the licence check. Once installed,
though, its scroll lock (`react-remove-scroll` → `react-style-singleton`) injects a `<style>` element at run time.
The nonce-only `style-src` in `proxy.ts` blocks that element, and adding `'unsafe-inline'` is not acceptable.
**Decision.**
- `packages/ui/src/confirm-dialog.tsx` wraps `<dialog role="alertdialog">` opened with `showModal()`. The browser
  provides the inert background, the focus trap, Escape and the return of focus to the opener.
- The dialog cannot be closed while a change is pending. Its confirm button stays disabled, with the reason given as
  text, until the dialog's inputs are valid.
- Radix was removed again, and the lockfile is back to its earlier state. The dependency register records why.
**Tests.**
- `packages/ui/src/__tests__/confirm-dialog.test.tsx` covers labelling, the blocked reason, pending and axe.
- E2E covers Escape, focus return, and Cancel, at every width on the guardian page and at 1280 px in admin:
  `admin.spec.ts`, `auth.spec.ts` (erasure) and `minor-guardian.spec.ts` (withdrawal).

## ADR-033 Refresh-token reuse: one generation, with a 20-second grace for concurrent tabs
**Status:** Accepted (M1)
**Context.** Two tabs refreshing at the same moment both present the same refresh token. Strict reuse detection
revoked the whole session family and signed the user out. The spec auditor flagged this.
**Decision.**
- If the previous generation of a refresh token is presented within 20 s of its rotation (`REFRESH_GRACE`), the
  server issues a new access token only. It sets no new refresh cookie and does not rotate again.
- Outside the grace window, reuse revokes the session family as before.
- Older generations are not tracked yet, and the user is not alerted about reuse. Both are follow-ups.
**Tests.** `test_concurrent_refresh_from_two_tabs_keeps_the_session`, and
`test_refresh_rotates_and_reuse_revokes_family` with the rotation backdated 30 s.

## ADR-034 Account-lockout responses are indistinguishable from a wrong password
**Status:** Accepted (M1)
**Context.** A locked account used to answer 429 `too_many_attempts` even when the password was right. That told an
attacker the email was registered. Registration and forgot-password had similar timing and status tells.
**Decision.**
- Login always verifies the password. A locked account returns the same 401 `invalid_credentials` body as a wrong
  password or an unknown email. That message says sign-in may be paused and suggests waiting or resetting the
  password.
- Registering an existing email still hashes a password, so it takes the same time.
- Forgot-password answers the same when the mail provider is down. The failure is logged.
**Lockout timing.** After 5 failures sign-in pauses for 30 s, doubling with each further failure up to 60 min (`login_max_failures`, `login_lockout_base_seconds`). More than 10 attempts in 15 min for one submitted email answer 429 whether or not it has an account, so the limit reveals nothing.
**Trade-off.** Lockout keyed on the account alone lets anyone keep a known account paused (up to 60 min at a time). Keying on
account plus IP, with an unlock-by-email link, is a follow-up.
**Tests.** `test_lockout_after_repeated_failures`, `test_register_does_the_same_work_for_an_existing_email`,
`test_forgot_password_answers_the_same_without_a_mail_provider`.

## ADR-035 Deployed environments fail closed at start-up
**Status:** Accepted (M1)
**Context.** `EXAMVERSE_ENVIRONMENT` defaulted to `development`. A deployment that forgot to set it would expose the
dev mailbox route and run with development settings (security review H1).
**Decision.**
- `environment` is required and has no default. The API Dockerfile sets `production`.
- Any environment that is not dev-like is validated at start-up, and the process refuses to start if any of these
  fails:
  - debug is off;
  - cookies are Secure;
  - origins and the public base URL use https;
  - the signing key id is not the dev key;
  - Valkey is configured;
  - the breached-password check is on;
  - 32-byte HMAC and data keys are set;
  - the rate-limit multiplier is 1;
  - dev routes are off.
- Dev routes also need `EXAMVERSE_ENABLE_DEV_ROUTES=true` in a dev-like environment.
- `/health/deps` is served by the API app only, not the exam app.
- The Dockerfile runs uvicorn with `--no-access-log`, because the app logs requests itself, by route template
  (ADR-030).
**Tests.**
- `test_deployed_settings_guards[staging|production]` (11 cases each) and `test_environment_has_no_default`.
- `test_dev_routes_need_the_explicit_opt_in`.
- `scripts/validate-compose.mjs` checks the Dockerfile flags and that compose healthchecks hit real routes.

## ADR-036 Staff account changes need the password, the current version and a protected-target check
**Status:** Accepted (M1)
**Context.** The security review found three gaps:
- M4: TOTP setup needed no re-authentication, and a lost authenticator had no recovery path.
- M5: an ADMIN could change a SUPER_ADMIN's roles.
- Admin changes had no optimistic concurrency.
**Decision.**
- Role changes, suspension and the new `POST /admin/users/{id}/totp-reset` carry `{password, version}`. The
  password is re-verified, and these calls are rate-limited (10 per 10 minutes).
- The target row is locked. A stale version returns 409 `version_conflict`.
- Only a SUPER_ADMIN may act on a SUPER_ADMIN or ADMIN account.
- The last-SUPER_ADMIN guard locks every active SUPER_ADMIN grant before it counts them.
- `POST /auth/totp/setup` needs the password.
- A TOTP reset clears the secret, ends the target's sessions and is audited. Recovery codes are a follow-up.
- Every signed-in request also counts against a per-user limit (600 per 5 minutes, configurable).
**Tests.**
- `test_admin_cannot_touch_a_super_admin_account`, `test_admin_changes_need_password_and_current_version`,
  `test_totp_setup_needs_the_password`, `test_admin_resets_a_lost_authenticator`.
- `test_signed_in_requests_are_limited_per_user`.
- The pinned role table `EXPECTED_ROLES` in `test_authorization.py`.

## ADR-037 Forms submit only after hydration
**Status:** Accepted (M1)
**Context.** In E2E at 768 px, a click on "Sign in" before React hydrated made the browser submit the form natively
with GET. The email and password ended up in the URL, and so in history and server logs.
**Decision.**
- Every `<form>` declares `method="post"`.
- Every submit control is `SubmitButton`, which stays disabled until hydration (`useSyncExternalStore`).
- A guard test fails the build if a form lacks `method="post"` or if a `type="submit"` appears in `apps/web/src`.
**Tests.**
- `apps/web/src/lib/__tests__/forms.test.ts` and `packages/ui/src/__tests__/submit-button.test.tsx`.
- E2E "credentials typed before the page finishes loading are used when signing in".

## ADR-038 Under-18 registration has three independent locks
**Status:** Accepted (M1)
**Context.** The M1 spec audit found that any ADMIN could switch on `identity.minor_registration.enabled` in
production. Production has no guardian verification method yet (Q5). A minor could therefore register, and their
name, email and date of birth would be stored, with no way for a guardian to consent. That conflicts with spec J2
and the Q5 decision.
**Decision.**
1. Registration refuses an under-18 account unless the flag is on **and** a guardian verifier exists in the
   environment (`identity/guardian_verifier.guardian_verification_available`). No verifier is configured outside
   development and test, so production refuses minors whatever the flag says.
2. The flag cannot be turned on while no verifier exists: 409 `guardian_verification_unavailable`.
3. The flag is protected like Gemini: only a SUPER_ADMIN may change it, and enabling it needs a legal review reference.
- Flag writes now go through `platform.flags.change` (version check included), so identity no longer mutates
  platform rows itself.
**Tests.**
- `test_no_minor_is_registered_where_no_guardian_can_be_verified`, `test_minor_registration_flag_is_guarded` and
  `test_no_guardian_verification_in_deployed_environments`.
- Removing any one of the three locks fails a test (mutation-checked on 15 Dec 2026).

## ADR-039 Answer keys name options by label; one pure scorer serves practice and exams
**Status:** Accepted (M2)
**Context.** DATABASE_DESIGN §4.1 sketched `answer_spec` and keys with option ids. Option rows get generated UUIDs
when a version is written, so a key written before its options (import, review edits, a re-import of the same
paper) would have to be rewritten after every insert. Scoring is also needed in two places: practice reveal in M2,
and attempt scoring in M6.
**Decision.**
1. Specs, keys and responses refer to options by **label** within a version: `A`–`E`, or by side for match columns.
   The labels are unique per version and side (`question_options_label_uq`). A new version is a new label space,
   so labels are never ambiguous.
2. `examverse_api/questions/` holds pure types and functions with no I/O, AI, OCR or HTTP:
   - `types.py`: discriminated unions on `type` for all 12 question types.
   - `validation.py`: spec/key/response cross-checks.
   - `marking.py`: rules and schemes read from data only, with precedence section+type → section → type → default.
   - `scoring.py`: Decimal-only scoring.
   - `hashing.py`.
   The exam path may import this package in M6, and the import-linter contract keeps AI modules out of it.
3. Typed numbers are plain decimal notation only (no exponents or separators). A malformed number scores WRONG,
   not an error, so an attempt can always be scored. DESCRIPTIVE answers, and code with no stated output, are
   NEEDS_REVIEW with no marks. Code is never executed (ADR-021, ADR-022).
4. Partial credit has three modes, all set by data (`NONE`, `PER_CORRECT_IF_NO_WRONG` with an optional
   `per_option`, `PROPORTIONAL`). No exam's scheme appears in code.
**Consequences.** A scorer change is a change for practice and exams together, and is covered by one test file.
Bonus and dropped questions are decided by the attempt scorer in M6, not per response.
**Tests.**
- `tests/unit/test_question_domain.py`: store round trip, answer validation and scoring for every type, plus
  refused keys and responses, marking precedence, number parsing, the content hash and coverage.
- Mutation-checked: removing the no-wrong-pick guard, making relative tolerance exclusive, and dropping the
  one-to-one check each fail it.

## ADR-040 Public content is read through a separate read-only pool, with rights checked twice
**Status:** Accepted (M2)
**Context.** Spec F2 and docs/PROJECT_RULES.md require rights enforcement "in the service layer and database queries, not only
the UI". One missed `WHERE` in a public query would otherwise publish content whose rights are unknown.
**Decision.**
1. **A separate pool.** The api role opens a second engine as `examverse_public` (group `app_public_ro`) with
   `default_transaction_read_only=on`. `core.deps.get_public_session` is the only way to reach it. If it is not
   configured, public content answers 503 `public_content_unavailable`; it never falls back to the read-write pool.
   Deployed settings refuse to start the api role without `database_public_url`.
2. **Two independent layers.**
   - Row-level security on the content tables (DATABASE_DESIGN §11).
   - The explicit `PUBLIC` predicate in `questions/service_public.py`, including
     `questions.question_rights_allow_public`.
   Mutation-checked on 16 Dec 2026: either layer alone keeps every uncleared question out, and removing both fails
   four API tests.
3. **Route inventory.** Each session dependency carries `__db_pool__`.
   `test_public_content_uses_public_pool` requires that:
   - every public route outside a reviewed identity/health list reads only through the public pool;
   - no content route under `/exams`, `/questions` or `/syllabi` touches the read-write pool;
   - no route reads data through both pools.
   The authentication dependency is the one exception. It loads the caller's own session from identity tables on
   the read-write pool; that is not content.
4. **Practice check.** Any signed-in user may use practice check, not only STUDENT. Reviewers answer questions the
   way students do, and the check reveals only a key that is already public for that question. Anonymous visitors
   may not: a check reveals the key, and it is rate-limited per user.
5. **Module boundaries.** Modules read each other only through service functions: catalogue (papers, marking
   rule), syllabus (node descendants) and rights (`v_public_sources`). A page of questions costs a fixed number of
   queries, never one per question.
**Tests.** `test_public_content_api.py`, `test_public_content_uses_public_pool`, `test_public_pool_is_read_only`,
and `test_models_match_schema.py`, which checks that the ORM maps exactly the migration's columns for every table.

## ADR-041 Staff content workflow: separation of duties, an explicit rights state machine, frozen syllabi
**Status:** Accepted (M2)
**Context.** Spec E1/F and CONTENT_RIGHTS_POLICY require that nothing is public without cleared rights and human
review, and that a content manager cannot both write and clear content.
**Decision.**
1. **Question workflow.** DRAFT → IN_REVIEW → APPROVED → PUBLISHED → WITHDRAWN, with reject (reason required)
   returning to DRAFT. Authors (CM, AD, SA) create, edit and submit; reviewers (QR, AD, SA) approve or reject; only
   AD or SA publish and withdraw. The author of the current version can never approve it (403 `own_work`), whatever
   their role. Any content edit writes a new `question_versions` row and resets the question to DRAFT/UNVERIFIED, so
   changed text is always reviewed again. A PUBLISHED question must be withdrawn before any edit (409
   `withdraw_first`); publishing locks the version row (database trigger, ADR-039).
2. **Publish check equals read filter.** Publish requires at least one source link and that every linked source,
   plus the key's source, passes `rights.source_allows_public`, the same SQL function the public read path uses,
   so the two cannot disagree. Rights are still re-checked on every public read: a later takedown hides the
   question without touching it.
3. **Rights state machine** (`rights/service_admin.py`). RIGHTS_UNKNOWN → PRIVATE_PROCESSING_ONLY or
   RIGHTS_REJECTED; PRIVATE_PROCESSING_ONLY → one of the four verified statuses or RIGHTS_REJECTED; verified →
   TAKEDOWN_PENDING (official and commercial also back to PRIVATE_PROCESSING_ONLY); TAKEDOWN_PENDING → REMOVED.
   PERSONAL_PRIVATE_USE, REMOVED and RIGHTS_REJECTED are terminal here (restore belongs to the takedown workflow,
   M3). A content manager may make only the first move. Each verified status needs its evidence: a stored
   permission document (plus a legal sign-off reference when the source has a site policy, because a site's
   copyright notice is not permission), a licence agreement, a licence name, version and URL, or public-domain
   evidence. It also needs an explicit grant (public display, geographic scope, expiry not in the past). Leaving a
   verified status clears every public permission and the approval at once; the history stays in the audit log.
4. **Syllabus versions** are editable only while DRAFT. Once ACTIVE they are frozen because tags and analytics point
   at their nodes; change is a new version plus node mappings. Node codes are immutable (`node_key` is the code
   path). Topic tags made through the admin API are human decisions and are stored APPROVED with the tagger as
   approver. They must be nodes of the exam's active syllabus, so no invented topics.
5. **Coverage recompute** runs in the request. It is a few aggregate queries per exam, counts VERIFIED questions
   that are not withdrawn or dropped, and refuses impossible counts (409 `coverage_inconsistent`). It moves to a
   worker if an exam ever has thousands of papers.
6. **Concurrency and replay.** Every update carries the `version` it was based on (stale → 409
   `version_conflict`); creates accept Idempotency-Key; every change writes an audit row with before and after.
**Tests.** `test_admin_content_api.py`: the workflow end to end, own-work refusal, rights refusal at publish,
takedown hiding content, evidence and transition rules, spec/option/key validation, idempotent create, syllabus
lifecycle and tags, and coverage counts. The role-by-route matrix (`test_authorization.py`) covers every admin
route. Mutation-checked on 16 Dec 2026: removing the own-work check, the publish rights check or the CM limit on
rights moves each fails at least one test.

## ADR-042 Question rendering: restricted Markdown, MathML-only KaTeX, tables cleaned twice
**Status:** Accepted (M2)
**Context.** Question text comes from official papers, licensed books and staff typing, and later from OCR (M4).
All of it is untrusted, and it must render math, tables, Hindi and code safely in server components.
**Decision.**
1. **Restricted Markdown, our own parser** (`components/question/rich-text.tsx`, about 150 lines, no dependency).
   It handles paragraphs with single line breaks kept, lists, bold, italic, inline code, fenced code, and inline
   and display math. It has no raw HTML, links or images: everything except math is a React text node. A
   general Markdown library would bring HTML and link handling we would then have to switch off.
2. **KaTeX 0.19.1 with `output: "mathml"`, `trust: false`, `maxExpand: 500`, `maxSize: 20`, `throwOnError: true`.**
   MathML needs no KaTeX fonts or CSS (smaller pages) and is read by screen readers. A formula KaTeX cannot parse
   is shown as its source in a labelled `<code>`, never dropped. Untrusted commands (`\href`, `\htmlData`,
   `\includegraphics`) render as inert text.
3. **Tables** (`TABLE_HTML` assets) are cleaned with nh3 0.3.8 to a table-only allow-list (structure; b, i, sub,
   sup, br, p; colspan, rowspan and scope with bounded values) when written, and again on every public read. A row
   that bypassed the API is still cleaned. They are rendered in a labelled, keyboard-scrollable region, styled with
   tokens because the clean markup carries no classes.
4. **Assets belong to the question, not a version.** Adding or removing one is therefore a content change: it is
   refused on a PUBLISHED question and sends the question back for review.
5. **Images move to M3.** Uploads need the document upload-safety pipeline (magic bytes, size and dimension
   limits, ClamAV). Until it exists no image can enter the bank; an image asset row shows its alt text as a
   figure caption.
6. **Answer specs are parsed with zod on the client** (`lib/question-spec.ts`, mirroring ADR-039). An unknown or
   malformed spec shows "cannot be displayed" rather than guessing. Origin labels are always visible, and AI
   content is labelled "AI-generated, reviewed by a person", never official.
**Tests.** `rich-text.test.tsx` (MathML, refused commands, parse-error fallback, expansion limit, no HTML, links or
images, Hindi `lang`), `question-view.test.tsx` (every question type, passage, starter code, origin and demo labels,
translation fallback, tables, attribution, unknown spec), `test_table_sanitiser.py` (hostile markup, refusals,
idempotent read cleaning), and table assets in `test_admin_content_api.py`.
