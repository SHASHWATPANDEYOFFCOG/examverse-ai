# ExamVerse AI — Security model

Status: Milestone 0 draft · 14 December 2026 · Spec Part J1 (OWASP ASVS 5.0, Level 2), J2, F1, F3
Full requirement-by-requirement mapping (all 253 ASVS 5.0.0 Level 1 + Level 2 requirements, generated from the official
OWASP file): **`docs/security/ASVS_5.0_L2_MAPPING.md`**. Requirement ids are cited as `v5.0.0-x.y.z`.

## 1. Assets

| Asset | Why it matters |
| --- | --- |
| Students' personal data (incl. children's) | DPDP Act; trust; children need guardian consent |
| Live-attempt answer keys and solutions | Exam integrity; leaking them before submission breaks mocks |
| Unpublished / rights-restricted content | Copyright exposure; RIGHTS_UNKNOWN content must never be public |
| Students' private uploads (mode A) | Their own material; must never leak to others or the bank |
| Acknowledged answers | Must never be lost or altered |
| Admin capabilities (publish, rights, roles, AI budgets) | Abuse = mass publication, data exposure, spend |
| AI provider keys and spend | Financial loss, provider terms violations |
| Audit trail | Accountability, legal evidence |

## 2. Actors and trust boundaries

```mermaid
flowchart LR
  A[Anonymous internet user] -->|TB1: public edge| P[Reverse proxy / CDN]
  S[Student / Guardian] -->|TB1| P
  St[Staff: reviewer, CM, admin] -->|TB1 + TOTP for admins| P
  P -->|TB2: app network| W[web]
  P --> API[api]
  P --> EX[exam]
  API -->|TB3: data network, per-role DB creds| DB[(PostgreSQL)]
  EX --> DB
  API --> VK[(Valkey)]
  WK[workers] --> DB
  WK -->|TB4: untrusted content processing| PARSE[parsers, OCR, LibreOffice]
  WK -->|TB5: third-party AI| LLM[AI providers]
  WK --> AV[ClamAV]
  U[Uploaded documents] -.untrusted.-> WK
```

TB1 internet edge · TB2 app network · TB3 data network · TB4 untrusted document processing (sandboxed workers, no
egress) · TB5 third-party AI (content only, no personal data).

## 3. Threat model (STRIDE per flow)

| # | Threat | Flow | Mitigation | ASVS |
| --- | --- | --- | --- | --- |
| T1 | Credential stuffing / brute force on login | Auth | Rate limits per IP and account, progressive lockout, breached-password check, generic errors, TOTP for admins | v5.0.0-6.3.1, v5.0.0-6.2.12, v5.0.0-2.4.1 |
| T2 | Session theft / refresh-token replay | Auth | HttpOnly `__Host-` cookies, short access tokens, refresh rotation with family revocation on reuse, re-auth for sensitive actions | v5.0.0-3.3.1–3.3.4, v5.0.0-7.2.x, v5.0.0-7.5.1 |
| T3 | CSRF on cookie-authenticated writes | All writes | Double-submit token + Origin/Sec-Fetch-Site check + SameSite | v5.0.0-3.5.1–3.5.3 |
| T4 | Broken object-level authorisation (student reads another's attempt, private upload or result) | Attempts, documents, results | Object-level checks in services; 404 for not-visible objects; role × endpoint test matrix | v5.0.0-8.2.2, v5.0.0-8.2.1 |
| T5 | Privilege escalation to admin functions | Admin API | Separate `/admin` routes, staff roles, TOTP, role grants only by AD/SA, audited | v5.0.0-8.2.1, v5.0.0-6.3.3, v5.0.0-7.5.1 |
| T6 | Answer key leakage during a live attempt | Exam pool | Attempt endpoints never serialise keys (separate response models without key fields); `exam` pool reads keys only inside scoring transaction; contract test scans responses for key fields | v5.0.0-8.2.3, v5.0.0-14.2.x |
| T7 | Rights bypass: RIGHTS_UNKNOWN or expired content exposed via search, sitemap, export, offline pack or mock | Public reads | Service filter + view + RLS for `app_public_ro` + route-inventory test (CONTENT_RIGHTS_POLICY §5) | v5.0.0-8.2.x, v5.0.0-13.2.x |
| T8 | Bulk scraping / question-bank export | Public reads | Rate limits, per-user daily read caps, scraping detection, no bulk export endpoints for students, offline packs signed and expiring | v5.0.0-2.4.1 |
| T9 | XSS via question Markdown, LaTeX, option text, alt text, filenames | Render | Server-side sanitisation (nh3 allow-list), KaTeX `trust: false`, CSP with nonces, React escaping, no `dangerouslySetInnerHTML` except sanitised output from one audited component | v5.0.0-1.3.x, v5.0.0-3.4.3 |
| T10 | Malicious uploads (malware, polyglots, zip/decompression bombs, malformed PDFs exploiting parsers) | Ingestion | Size/page limits, magic bytes, ClamAV, quarantine, parsers in sandboxed worker containers without network egress, timeouts | v5.0.0-5.2.x, v5.0.0-5.3.x |
| T11 | Path traversal / overwrite in storage | Ingestion | Random object keys, no user-controlled paths, separate prefixes per mode | v5.0.0-5.3.2 |
| T12 | Prompt injection via documents (change classification, claim official status, exfiltrate prompts) | AI | Quoted untrusted blocks, no tools, constrained schemas and taxonomy enums, injection heuristics, human review | (AI_GATEWAY §8) |
| T13 | Personal data sent to LLM providers | AI | Content-only request builders, PII guard, import contracts, minors' uploads local-only | v5.0.0-14.2.x |
| T14 | AI cost abuse (student triggers expensive jobs) | AI | Feature flags, per-user quotas, budgets with no paid-to-paid fallback, alerts | v5.0.0-2.4.1 |
| T15 | Secrets leakage (keys in bundles, logs, errors) | All | Server-only secrets, `NEXT_PUBLIC_` lint rule, secret scanning, log redaction, generic errors | v5.0.0-13.3.x, v5.0.0-13.4.x, v5.0.0-16.5.1 |
| T16 | SQL injection | API | ORM/parameterised queries only, ruff security rules, SAST | v5.0.0-1.2.x |
| T17 | SSRF | Workers | No user-supplied URL fetching in MVP; source URLs are stored as text, never fetched automatically; AI/email hosts allow-listed for egress | v5.0.0-1.3.x |
| T18 | Tampering with audit logs by a compromised app role | Platform | Append-only grants + trigger + hash chain + off-box log copy | v5.0.0-16.4.x |
| T19 | Duplicate/forged submissions, timer manipulation | Exam pool | Server deadline, idempotent atomic submit, seq-based autosave, write token per device, late-write rejection | v5.0.0-2.3.x |
| T20 | Under-18 processing without consent | Identity | Account state gate in auth dependency: `PENDING_GUARDIAN_CONSENT` users can reach only consent/privacy endpoints | PRIVACY_AND_DPDP §5 |
| T21 | Guardian impersonation (child "consents" as guardian) | Consent | Verified adult method, guardian account separate from child, different contact required, manual review fallback, audit | PRIVACY_AND_DPDP §5 |
| T22 | Denial of service on exam traffic from ingestion/AI load | Infra | Separate exam pool, own DB pool, bulkheads, queue isolation | v5.0.0-15.2.x |
| T23 | Supply-chain compromise | Build | Lockfiles; Compose service images pinned to version tags, but Dockerfile base images use floating tags (`python:3.13-slim`, `node:24-alpine`) and **nothing is pinned by digest yet** (follow-up, security L9), gitleaks download checked against its SHA-256, licence + advisory scans (pip-audit, pnpm audit), minimal base images, CI with least-privilege tokens | v5.0.0-15.2.1 |

## 4. Key controls (specification for Milestone 1+)

### Authentication (v5.0.0-6.x)

- Argon2id (argon2-cffi) parameters chosen by benchmark in M1 to take ~250 ms on production hardware (start: memory
  64 MiB, time cost 3, parallelism 1); rehash on login when parameters change (v5.0.0-11.4.2).
- Passwords: ≥ 8 characters, up to 128, any characters, no composition rules, breached-password check (v5.0.0-6.2.12).
- TOTP required for SUPER_ADMIN and ADMIN at every login; optional for other staff. Setting it up needs the password
  again (ADR-036).
- **Recovery (as built in M1):** a lost authenticator is reset by a SUPER_ADMIN, or an ADMIN for non-admin accounts,
  through `POST /admin/users/{id}/totp-reset`. The reset needs the acting admin's password and a reason, ends the
  target's sessions and is audited. **Not built yet:** 10 single-use recovery codes stored hashed (follow-up).
- Lockout: after 5 failures sign-in pauses for 30 s, doubling with each further failure up to 60 min. Separately, more than 10 attempts in 15 min for one submitted email address answer 429 `rate_limited`, whether or not the address has an account. A paused account answers with the same 401 as a wrong password
  or an unknown email (ADR-034), so it does not reveal that the account exists. **Known gap:** anyone can lock a known
  account; keying on account plus IP is a follow-up.
- Email verification and password reset tokens: 256-bit random, stored as SHA-256, single use, 30–60 min expiry.

### Sessions and tokens (v5.0.0-7.x, v5.0.0-9.x)

- Access token: JWT ES256, 10 min, claims `sub`, `sid`, `roles`, `age_band`, `iat`, `exp`, `iss`, `aud`, `typ=access`,
  key id; validated with an algorithm allow-list.
- Refresh token: opaque 256-bit, stored hashed in `user_sessions`, rotated on every use. Reuse of the previous token
  more than 20 s after rotation revokes the whole family. Within 20 s (two tabs refreshing together) it earns an access
  token only (ADR-033). **Not built yet:** detection of generations older than the previous one, and a user alert on
  reuse (follow-ups).
- Staff sessions: idle 30 min / absolute 12 h. Student sessions: idle 7 days / absolute 30 days.
- Attempt write token: separate opaque token per attempt and device, rotated on takeover.

### Authorisation (v5.0.0-8.x)

- A FastAPI dependency resolves the principal and **must** be declared on every route (a test enumerates routes and
  fails if any route lacks an explicit `public`, `authenticated(roles=...)` or `staff(roles=...)` marker).
- Object-level checks live in service methods, not routers; queries for private objects always include the owner
  predicate.
- Public data routes will use the `app_public_ro` pool (RLS) from M2, when the first public content routes exist. In M1
  every route uses the API pool (`app_rw`); the exam app uses `app_exam`.
- Rate limits: per IP and per account on auth routes, plus a per-user limit on every signed-in request (600 per 5 min,
  `EXAMVERSE_USER_RATE_LIMIT`). Re-authenticated staff actions allow 10 per 10 min.
- Deployed environments refuse to start with unsafe settings (ADR-035).

### Browser security (v5.0.0-3.x)

- CSP: `default-src 'self'; script-src 'self' 'nonce-…' 'strict-dynamic'; style-src 'self' 'nonce-…'; img-src 'self'
  data: blob: https://<cdn>; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none';
  form-action 'self'; object-src 'none'` (KaTeX inline styles handled via nonce or hashes — verified in M2).
- HSTS `max-age=63072000; includeSubDomains` (preload after launch), `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` minimal, `Cross-Origin-Opener-Policy: same-origin`.

### Data protection (v5.0.0-14.x)

- Private responses `Cache-Control: no-store`; logout sends `Clear-Site-Data` and the client clears IndexedDB.
- No personal data in URLs, logs or analytics events; hashed IPs.
- Encryption at rest by the managed provider; app-level AES-256-GCM for TOTP secrets and push subscriptions.

### Logging and errors (v5.0.0-16.x)

- Security events and admin actions to `audit_logs` (append-only, hash-chained) and structured logs; problem+json
  errors without internals; Sentry with scrubbing.

## 5. Security testing plan

| When | Test |
| --- | --- |
| Every PR (M1+) | ruff security rules, mypy, tsc, unit + authorisation matrix, rights matrix, dependency/licence/secret scans |
| Every milestone | `security-reviewer` agent on the diff; ASVS mapping rows for the milestone moved to IMPLEMENTED with test references |
| M3 | Upload abuse suite (EICAR, polyglots, bombs, malformed PDFs), prompt-injection suite |
| M6 | Exam-integrity suite (key leakage scan, timer, duplicate submit, takeover) |
| M8 | Authenticated DAST against staging (tool chosen via licence gate; OWASP ZAP is Apache-2.0 — verify), external TLS/header scan, container scan, manual review of admin flows, optional third-party penetration test |

## 6. Residual risks (accepted for now, revisit)

| Risk | Note |
| --- | --- |
| Native parser vulnerabilities (PDFium, Paddle, LibreOffice) | Mitigated by sandboxing and patching cadence, not eliminated |
| Guardian verification strength | Depends on the method chosen with counsel (Q5) |
| Scraping by many low-volume accounts | Detection heuristics only; legal terms back them up |
| MFA not mandatory for students | ASVS L2 v5.0.0-6.3.3 expects MFA (or equivalent) for all users; we require TOTP for SUPER_ADMIN/ADMIN and offer it to everyone else. Owner decision Q10 |
| Python 3.13 security-only status | Patched until Oct 2029; move off when Paddle supports newer Python (ADR-006) |
