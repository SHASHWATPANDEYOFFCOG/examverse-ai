# ExamVerse AI — Privacy and DPDP compliance design

Status: Milestone 0 draft · 14 December 2026 · Spec Parts B7, F3, J2; research `legal-and-compliance.md`
This is a product and engineering design to brief counsel, not legal advice. Items marked **[counsel]** need the
owner's lawyer. Statements about the DPDP Rules 2025 timelines below come from the research notes; anything marked
**[verify]** must be checked against the notified text before it is relied on.

## 1. Legal frame (summary)

- Digital Personal Data Protection Act 2023 and DPDP Rules 2025 (notified 14 November 2025, phased in over about
  18 months). ExamVerse is a **data fiduciary**.
- A **child** is anyone under 18. Processing a child's data needs **verifiable consent of a parent or lawful
  guardian** (Rule 10). Tracking, behavioural monitoring and targeted advertising directed at children are restricted.
- Whether the educational-institution exemption applies to a commercial prep platform is doubtful and is **[counsel]**;
  this design assumes it does **not** apply.
- IT (Intermediary) Rules amendments in force 20 February 2026: labelling of synthetically generated content and a
  grievance/takedown process.
- Provider terms: Gemini API not for services likely accessed by under-18s; OpenAI requires zero data retention before
  processing children's personal data (we send none).

## 2. Data inventory

| Category | Fields | Purpose (consent purpose code) | Source | Storage | Shared with | Retention |
| --- | --- | --- | --- | --- | --- | --- |
| Account | email, password hash, display name, preferred language | Provide the service (`ACCOUNT`) | User | PostgreSQL | Email provider (address only, for transactional mail) | Life of account + §8 |
| Age | date of birth, derived age band | Determine child status (legal obligation) | User | PostgreSQL | Nobody | Life of account |
| Guardian | guardian contact, relationship, verification outcome/token reference (never raw ID numbers) | Verifiable consent | Guardian | PostgreSQL; evidence refs in private storage | Verification provider if used (DigiLocker/token provider) **[counsel]** | Life of child account + 3 years **[counsel]** |
| Consent records | purpose, action, notice version, method, timestamps | Demonstrate consent (legal obligation) | System | PostgreSQL (append-only) | — | 7 years **[counsel]** |
| Learning data | attempts, responses, scores, time spent, bookmarks, notes, progress | Learning analytics (`LEARNING_ANALYTICS`) | User activity | PostgreSQL | Nobody; never to LLM providers | Life of account |
| Private uploads | documents, extracted content | Personal practice (`PRIVATE_UPLOAD_PROCESSING`) | User | Private object storage, PostgreSQL | Cloud LLM only as anonymous content for adults who consented; minors: local models only | Until deleted by user; purge within 30 days |
| Security logs | hashed IP, user-agent summary, session events, audit logs | Security (legitimate use / legal obligation **[counsel]**) | System | PostgreSQL, log store | Sentry (scrubbed) | Sessions 30 days post-expiry; logs 1 year **[verify]** |
| Product analytics | page events (no fingerprinting) | Improve product (`PRODUCT_ANALYTICS`) | User activity | Self-hosted metrics | Nobody | 13 months, aggregated after 90 days |
| Communications | notification preferences, email updates opt-in | `EMAIL_UPDATES` | User | PostgreSQL | Email provider | Until withdrawn |
| DSRs and grievances | request details, outcome | Legal obligation | User | PostgreSQL | — | 3 years **[counsel]** |

Not collected: Aadhaar numbers, phone contacts, precise location, device fingerprints, photos of the user, social logins
(MVP).

## 3. Notices

- Standalone privacy notice per type (`GENERAL`, `CHILD_GUARDIAN`, `COOKIE`, `AI_PROCESSING`) in English and Hindi,
  versioned in `privacy_notices`. Plain language, itemised: data collected, purposes, how to withdraw consent, how to
  exercise rights, grievance/DPO contact, how to complain to the Data Protection Board.
- Shown before consent at registration (not buried in terms); a consent change requires the current notice version.
- Notice updates: users are shown the new notice on next login; purposes whose basis changed require fresh consent.

## 4. Consent

- Granular per purpose: `ACCOUNT` (required to use the service), `LEARNING_ANALYTICS` (required for analytics features,
  explained), `PRODUCT_ANALYTICS`, `EMAIL_UPDATES`, `PRIVATE_UPLOAD_PROCESSING`, `AI_EXPLANATIONS` (optional; AI
  explanations use content only, but users may opt out of seeing AI features).
- No pre-ticked boxes. Withdrawal is as easy as giving (settings page, one click per purpose) and takes effect
  immediately; processing for that purpose stops and data is handled per §8.
- Every grant/withdraw is an append-only `consent_records` row with notice version and method.
- Consent managers (registered under the Rules) can be supported later via the same records **[counsel]**.

## 5. Under-18 flow (verifiable guardian consent)

```mermaid
sequenceDiagram
  participant C as Child (under 18)
  participant S as ExamVerse
  participant G as Guardian
  C->>S: register with DOB (age < 18)
  S->>S: account PENDING_GUARDIAN_CONSENT; no study data processed; no analytics scripts
  C->>S: guardian contact (email or phone)
  S->>G: single-use link /guardian/consent/[token] (72 h)
  G->>S: open link, sign in or create GUARDIAN account
  S->>G: identity/age verification (method below)
  G->>S: verification passes
  S->>G: child-data notice (en/hi), per-purpose choices
  G->>S: consent decisions
  S->>S: consent_records (given_by = guardian), child ACTIVE_MINOR
  S->>C: account active; tracking/profiling/marketing disabled
```

**Verification methods** (Rule 10 allows reliable identity/age details already held, details voluntarily provided, or a
virtual token from an entity entrusted by law **[verify]**; the method is a **[counsel]** decision):

| Method | How | Status |
| --- | --- | --- |
| `EXISTING_VERIFIED_ADULT_ACCOUNT` | Guardian already has an ExamVerse account whose adult age was verified by one of the methods below | Allowed once a base method exists |
| `DIGILOCKER_AGE_TOKEN` | Guardian authenticates with DigiLocker (or another government-backed service) and shares an age-over-18 attribute or token; we store only the token reference and outcome | **Recommended** — needs partner onboarding and counsel review |
| `VIRTUAL_TOKEN_PROVIDER` | A registered age-verification/token provider | Option if DigiLocker onboarding is slow |
| `MANUAL_DOCUMENT_REVIEW` | Guardian uploads an ID; staff verify; document deleted after 7 days, only outcome kept | Fallback only; higher risk, staff access audited |

Until the owner and counsel choose, M1 implements the flow with a pluggable `GuardianVerifier` interface and the
`MANUAL_DOCUMENT_REVIEW` adapter behind a feature flag in development only; production launch for minors is blocked
until a method is approved (feature flag `minors.registration.enabled` defaults off in production).

**Restrictions for `ACTIVE_MINOR` accounts:** no product-analytics events, no A/B experiments, no marketing emails, no
personalised promotions, no behavioural profiling beyond the student's own learning analytics that the guardian consented
to (`LEARNING_ANALYTICS`), no cloud LLM processing of their private uploads, no public profile features. Enforced by a
`user.is_minor` check in the analytics client loader, notification service and AI routing.

**Edge cases:** guardian under 18 → refused; same guardian for several children → separate consent per child; child
turns 18 → prompted to give their own consent; guardian withdraws → child account `RESTRICTED`, data handled per §8;
no consent in 14 days → pending account deleted.

## 6. Data-subject rights

| Right | Flow | Deadline (default, **[counsel]**) |
| --- | --- | --- |
| Access / summary | `/dashboard/privacy` → request → identity re-check (password re-entry) → export job (JSON + CSV of account, consents, attempts, notes, uploads list) → signed URL valid 24 h | 30 days |
| Correction | Edit in settings; DOB corrections need support review (affects child status) | 30 days |
| Erasure | Request → 7-day cancellation window → delete or anonymise: account and personal fields deleted; attempts anonymised (user id replaced with a tombstone id) for aggregate statistics only if counsel agrees, else deleted; private uploads and derived questions deleted; storage purge within 30 days; backups age out per backup retention | 30 days |
| Consent withdrawal | Immediate, per purpose | Immediate |
| Grievance | Form + displayed grievance officer/DPO contact; tracked as DSR | Per Rules **[verify]** (research cites a maximum period; confirm) |
| Nomination | Nominate another person to exercise rights on death/incapacity | 30 days |

Guardians exercise these rights for their child. Every DSR is tracked in `data_subject_requests` with `due_at` and
overdue alerts.

## 7. LLM and third-party boundaries

- No student personal data (names, contacts, ids, DOB, responses tied to an identity) is sent to any LLM provider.
  Enforced by request builders that accept only content types and by the PII guard (AI_GATEWAY §7).
- Sentry: `send_default_pii=False`, scrubbing of cookies, headers, request bodies, user emails; user id hashed.
- Email provider receives only the address and the message content needed.
- No third-party advertising or tracking scripts at all (simplest way to meet the child rules); fonts self-hosted.

## 8. Retention schedule (defaults, **[counsel]**)

| Data | Default |
| --- | --- |
| Pending minor accounts without consent | 14 days |
| Unverified email accounts | 30 days |
| Inactive accounts | Notify at 23 months (and 48 h before deletion), delete at 24 months **[verify against Rule 8 classes]** |
| Sessions | 30 days after expiry/revocation |
| Idempotency keys | 48 hours |
| Product analytics events | 13 months; aggregated after 90 days |
| Security/audit logs | Audit 7 years (minimised); access/security logs 1 year **[verify]** |
| Manual ID documents (fallback) | 7 days after decision |
| Backups | PITR window 7–14 days (provider-dependent) plus weekly logical dumps kept 8 weeks; erased data disappears from all backups within 8 weeks, and restores re-apply erasures from the DSR log before use |

Retention jobs run nightly in `beat`, are idempotent, and log counts (not contents).

## 9. Breach procedure

1. Detect: alerts (unusual export volume, auth anomalies, admin actions at odd times, Sentry), staff reports.
2. Contain within hours: revoke credentials/sessions, rotate secrets, block access paths, preserve evidence (logs snapshot).
3. Assess: data categories, number of principals, children involved, likely harm.
4. Notify: affected data principals without delay in plain language (what happened, likely consequences, what we did,
   what they can do, contact) and the Data Protection Board — initial intimation without delay and a detailed report
   within the period the Rules set (research indicates 72 hours **[verify]**).
5. Remediate and write a blameless postmortem; update controls and this document.
Runbook in `INCIDENT_RESPONSE.md` (drafted in M0; named contacts and counsel-confirmed timelines added before launch).

## 10. Security of personal data (link)

Encryption in transit (TLS 1.2+), at rest (managed disk encryption; TOTP secrets and push subscriptions additionally
encrypted with an application key from the secrets manager), least-privilege DB roles, audit logs, access reviews.
Full control mapping in SECURITY_MODEL.

## 11. Questions for counsel

1. Does any DPDP exemption (educational institutions, specific purposes) apply to ExamVerse? (Assumed no.)
2. Which guardian verification method(s) satisfy Rule 10 for us: DigiLocker token, a token provider, or manual review?
3. Is aggregated, anonymised attempt data retained after erasure acceptable, and what anonymisation standard applies?
4. Retention: inactivity deletion period for our class, log retention minimums, audit log period.
5. Breach notification content and timelines to the Board and principals.
6. Grievance response timeline and whether we must register with or support consent managers.
7. Whether learning analytics shown to a minor (their own progress) counts as "behavioural monitoring" under the Rules.
8. IT Rules 2026: obligations for labelling AI-generated text and diagrams, and takedown timelines that apply to us.
9. Cross-border transfer: AI providers and Sentry process data outside India — any restrictions for content-only payloads
   and scrubbed error data?
