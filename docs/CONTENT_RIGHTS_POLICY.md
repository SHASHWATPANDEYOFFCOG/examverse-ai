# ExamVerse AI — Content rights policy

Status: Milestone 0 draft · 14 December 2026 · Spec Parts B2, F2, G1, G5, L1; research `legal-and-compliance.md`
This is an engineering policy, not legal advice. Items marked **[counsel]** need sign-off from the owner's lawyer
before commercial launch.

## 1. Principles

1. Every piece of content (question, option, explanation, image, passage, document) is tied to at least one source
   record with a rights status.
2. Default status is `RIGHTS_UNKNOWN`: private processing only.
3. A government website's copyright policy is **evidence, not clearance**. It is recorded with exact text, URL and
   capture date, and needs legal sign-off before it supports `OFFICIAL_PERMISSION_VERIFIED`.
4. Enforcement lives in the service layer **and** the database (views + row-level security), not just the UI.
5. Private personal use (mode A) is separated from redistribution in code, storage paths and permissions.
6. Third-party coaching-site copies of papers are never used as sources.

## 2. Rights statuses

| Status | Meaning | Public display | Private processing | Who sets it |
| --- | --- | --- | --- | --- |
| `PUBLIC_DOMAIN_VERIFIED` | Verified out of copyright or dedicated to the public domain | Yes, with attribution where customary | Yes | ADMIN with evidence |
| `OPEN_LICENSE_VERIFIED` | Openly licensed (licence + version recorded) and its terms allow our use (commercial, derivatives as needed) | Yes, within licence terms, with required attribution | Yes | ADMIN with licence URL |
| `OFFICIAL_PERMISSION_VERIFIED` | Written permission from the rights holder (e.g. organising institute) | Yes, within the permission's scope and expiry | Yes | ADMIN with permission document; if based on a site policy, also `legal_signoff_ref` **[counsel]** |
| `COMMERCIAL_LICENSE_VERIFIED` | Signed licence agreement (books, publishers) **or** ExamVerse-owned original work (staff/contractor work-for-hire agreement on file) | Yes, within scope, territory, expiry | Yes | ADMIN with agreement |
| `PERSONAL_PRIVATE_USE` | A student's own upload (mode A) | Never (owner only) | Owner's personal practice only | System, at upload |
| `PRIVATE_PROCESSING_ONLY` | We may process internally (pipeline, coverage, internal analytics) but not display | No | Yes (staff only) | CONTENT_MANAGER/ADMIN |
| `RIGHTS_UNKNOWN` | Default | No | Staff-only processing | System default |
| `RIGHTS_REJECTED` | Rights holder refused or we determined we cannot use it | No | No further processing; retained for audit | ADMIN |
| `TAKEDOWN_PENDING` | Complaint received or proactive hold | No (hidden immediately) | Frozen | ADMIN (or automatically from a complaint) |
| `REMOVED` | Taken down / withdrawn permanently | No | No; content purged from public caches, retained privately only as legally required **[counsel]** | ADMIN |

The four `*_VERIFIED` statuses are the **allowed public statuses**. They also require: `allows_public_display = true`,
`'IN'` in `geographic_scope`, `approved_by` set, and not expired.

## 3. Transitions

```mermaid
stateDiagram-v2
  [*] --> RIGHTS_UNKNOWN
  RIGHTS_UNKNOWN --> PRIVATE_PROCESSING_ONLY: CM records intent + source
  RIGHTS_UNKNOWN --> RIGHTS_REJECTED
  PRIVATE_PROCESSING_ONLY --> OFFICIAL_PERMISSION_VERIFIED: AD + permission doc (+ legal sign-off if site policy)
  PRIVATE_PROCESSING_ONLY --> COMMERCIAL_LICENSE_VERIFIED: AD + agreement
  PRIVATE_PROCESSING_ONLY --> OPEN_LICENSE_VERIFIED: AD + licence URL/version
  PRIVATE_PROCESSING_ONLY --> PUBLIC_DOMAIN_VERIFIED: AD + evidence
  PRIVATE_PROCESSING_ONLY --> RIGHTS_REJECTED
  OFFICIAL_PERMISSION_VERIFIED --> TAKEDOWN_PENDING
  COMMERCIAL_LICENSE_VERIFIED --> TAKEDOWN_PENDING
  OPEN_LICENSE_VERIFIED --> TAKEDOWN_PENDING
  PUBLIC_DOMAIN_VERIFIED --> TAKEDOWN_PENDING
  TAKEDOWN_PENDING --> REMOVED
  TAKEDOWN_PENDING --> OFFICIAL_PERMISSION_VERIFIED: restore (previous status)
  OFFICIAL_PERMISSION_VERIFIED --> PRIVATE_PROCESSING_ONLY: permission expired/revoked
  COMMERCIAL_LICENSE_VERIFIED --> PRIVATE_PROCESSING_ONLY: licence expired
  PERSONAL_PRIVATE_USE --> PERSONAL_PRIVATE_USE: never changes (mode A cannot be promoted)
```

Rules: only ADMIN/SUPER_ADMIN move a source into an allowed public status; every transition writes
`content_review_history` and `audit_logs` with reason; `PERSONAL_PRIVATE_USE` sources cannot transition (a student who
owns rights to their material and wants to license it to us goes through a new admin source with an agreement).

## 4. Publication rules

A question is publicly visible only when **all** hold (implemented in `questions.question_is_public`, DATABASE_DESIGN §11):

1. `visibility_scope = BANK`, `publication_status = PUBLISHED`, a published version exists, not soft-deleted.
2. It has at least one linked source, and **every** linked source (stem, options, answer key, assets, translation)
   allows public display, is in scope for India, is approved and unexpired.
3. Classification approved by a reviewer and content verified (checked at publish time).

Solutions are displayed only when the solution's own source allows it (OFFICIAL/LICENSED) or it is ExamVerse-owned
(EXPERT_VERIFIED, AI_GENERATED) and passed review; the question itself must be public. AI solutions always show
"AI-generated, not official" until expert verification, and keep their AI provenance label after it.

`RIGHTS_UNKNOWN` content is never published, never added to public mocks, never exported, never in sitemaps.

## 5. Enforcement points

| Path | Service-layer check | Database check | Test |
| --- | --- | --- | --- |
| Public question list/search/detail (`/questions*`) | `questions.service.list_public/get_public` | `app_public_ro` role + RLS + `v_public_questions` | Parametrised over all 10 statuses × expiry states × publication states |
| Public solutions | `solutions.service.list_public` | RLS on explanations | Same matrix |
| Exam analytics (public) | Behind flag `analytics.public_exam.enabled`, **default off** until counsel answers whether statistics derived from `PRIVATE_PROCESSING_ONLY` sources may be published (§10 question 3). When on: counts only, question text never returned, repetition links shown only where both questions pass `question_is_public()` | views on public pool | Flag-off test; counts-only and text-leak tests |
| Mock builder (public/shared and platform mocks) | `mocks.service.select_questions(sharing=PUBLIC)` uses `rights.service.allowed_public_ids()` | CHECK `NOT (sharing=PUBLIC AND contains_private_content)` | Builder test with mixed sources |
| Mock delivery for existing attempts | `attempts.service.batch` re-checks every non-owner item at delivery time through the SQL function `rights.question_is_displayable(question_version_id)` (SECURITY DEFINER, the only rights object `app_exam` may execute; no Python import of the rights module); withdrawn items are replaced by a "content withdrawn" notice and excluded from scoring | — | Takedown-during-attempt test |
| Result review | `attempts.results` (results are part of the attempts module) hides content whose rights no longer allow display; score kept | — | Expiry-after-attempt test |
| Private mocks | owner-only. Selection predicate: `question_is_public(q)` **OR** (`q.origin = PRIVATE_UPLOAD` AND `q.owner_user_id = mock.owner_user_id`). Staff-only content (`RIGHTS_UNKNOWN`, `PRIVATE_PROCESSING_ONLY`, unpublished) can never enter a student's mock, private or not | `owner_user_id` checks; selection runs on the public pool plus the owner's own rows | Cross-user access test (404); builder test proving RIGHTS_UNKNOWN and PRIVATE_PROCESSING_ONLY items are never selected |
| Offline packs | rights checked at pack creation; packs expire (≤ 7 days) and are re-validated on refresh; revoked content removed on next sync | — | Pack refresh test |
| Exports (admin) | rights-filtered + audited | — | Export test |
| Sitemaps / SEO pages | built from `v_public_questions` only | public pool | Sitemap test |
| CDN cache | `Cache-Control max-age ≤ 60 s` on public question pages; purge by `Surrogate-Key` on rights/takedown events | — | Purge call asserted in event-handler test |

A route-inventory test enumerates every FastAPI route tagged `public` and asserts it depends on `PublicDB`
(the `app_public_ro` pool).

## 6. Expiry handling

- `beat` runs `rights.expire_sweep` every minute: finds sources/permissions/licences with `expires_at <= now()` that
  are still in an allowed status, moves them to `PRIVATE_PROCESSING_ONLY` (system actor), emits `rights.changed`
  outbox events (CDN purge, offline-pack invalidation, admin notification), and audits.
- Visibility does not depend on the sweep: the public check compares `expires_at > now()` at query time, so content is
  hidden the instant it expires; the sweep keeps statuses truthful and triggers side effects.
- Expiry alerts to admins at 30, 7 and 1 day before expiry.

## 7. Takedown workflow

```mermaid
sequenceDiagram
  participant RH as Rights holder
  participant P as /copyright form
  participant S as System
  participant AD as Admin
  RH->>P: complaint (work, URLs, good-faith statement, evidence)
  P->>S: copyright_complaints RECEIVED, acknowledgement email with reference
  S->>S: auto-create takedown_request, resolve URLs to sources/questions
  S->>S: affected content -> TAKEDOWN_PENDING (hidden immediately), CDN purge, audit
  AD->>S: review evidence within deadline
  alt valid
    AD->>S: decision REMOVE -> REMOVED, notify complainant
  else invalid
    AD->>S: decision RESTORE -> previous status, notify complainant with reasons
  end
```

Deadlines (configurable, defaults pending **[counsel]** review of IT Rules timelines): acknowledge within 24 h, decide
within 72 h; overdue items alert admins hourly. Attempts already taken keep scores; content is hidden in reviews.
Content-owner contact records live on the source (`question_sources.owner_contact_*`); evidence documents are stored privately; removal history is the
review history + audit log.

## 8. Attribution

`content_attributions` templates per source, language and placement (question footer, paper header, solution footer,
asset caption). Rendered by the `SourceAttribution` component for open and licensed material; required attribution
cannot be hidden by user preferences.

## 9. GATE CSE plan (MVP)

1. Download papers and keys only from the organising institute's official site; store originals with SHA-256, URL and
   download date as source evidence.
2. Record the site's copyright policy text, URL and capture date on the source.
3. Status `PRIVATE_PROCESSING_ONLY`: run the pipeline, build coverage and internal analytics, do not publish text.
4. Owner writes to the organising institute requesting permission for commercial display of papers and keys; the reply
   is stored as the permission document. Only then can an ADMIN set `OFFICIAL_PERMISSION_VERIFIED` (with counsel's
   sign-off on scope).
5. Each year/set/session is a separate paper so coverage stays exact.

## 10. Questions for counsel (rights)

1. Which exam authorities' papers and answer keys may be displayed commercially, and on what terms?
2. Does a site's general copyright policy count as permission for a commercial product?
3. Are question-level facts derived privately (topic counts, repetition statistics) publishable without displaying text?
4. Takedown response timelines under the IT Rules as amended in February 2026 for this kind of intermediary.
5. Retention of removed content and evidence: how long, and in what form?
6. Contributor (work-for-hire) agreement template for expert-authored questions and solutions.
7. Is recording ExamVerse-owned original work as `COMMERCIAL_LICENSE_VERIFIED` with `source_kind = EXAMVERSE_ORIGINAL` (ADR-016) adequate evidence of ownership?
