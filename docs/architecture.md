# Architecture

ExamVerse AI is three processes around one PostgreSQL database: a FastAPI service, a background worker, and a
Next.js web app. There is no message broker, cache server or object store to run; PostgreSQL holds the data, the job
queue, the AI response cache and private uploads.

```mermaid
flowchart LR
  B[Browser] -->|"same origin /api/v1/*"| W[Next.js 16 web app]
  W -->|rewrite| A[FastAPI API]
  A --> P[(PostgreSQL 18)]
  K[Worker] --> P
  A -. enqueue in same transaction .-> P
  K -->|"via AI gateway only"| L[(Claude API, optional)]
  A -->|"via AI gateway only"| L
```

The sections below are referenced from code comments as `architecture §n`.

## 1. Components

| Component | Path | Responsibility |
| --- | --- | --- |
| API | `apps/api/src/examverse/main.py`, `routers/` | Auth, catalogue, question bank, mocks and attempts, documents, editorial console |
| Services | `apps/api/src/examverse/services/` | Pure domain logic: text normalisation, similarity, scoring, classification, extraction, analytics |
| AI gateway | `apps/api/src/examverse/ai/` | The only path to a language model (§7) |
| Worker | `apps/api/src/examverse/worker.py` | Runs queued jobs: `analyse_question`, `process_document` |
| Migrations | `apps/api/migrations/` | Alembic; one initial schema plus the append-only audit trigger |
| Web | `apps/web/src/` | Public site, student area, live exam screen, editorial console |

## 2. Request path and sessions

- The browser only talks to the web origin. Next.js rewrites `/api/v1/*` to the API, so the refresh cookie is
  first-party and no CORS policy is needed in the default deployment.
- **Access tokens** are HS256 JWTs valid for 15 minutes, held in memory by the web app and sent as a bearer token.
- **Refresh tokens** are random, stored only as SHA-256 hashes, and travel in an `HttpOnly`, `SameSite=Strict`
  cookie scoped to `/api/v1/auth`. Every refresh rotates the token. Presenting a token that was already rotated is
  treated as theft: the whole token family is revoked and every device signs in again.
- Refresh and logout also require the `X-ExamVerse-CSRF: 1` header, which a cross-site form cannot send.
- Passwords are hashed with Argon2id. Unknown e-mails are checked against a dummy hash so response time does not
  reveal which accounts exist.
- Every error is an RFC 9457 problem document (`type`, `title`, `status`, `detail`, plus fields such as `errors` for
  validation or `version` for conflicts).

### Accounts for minors

Registration records the date of birth. Under 18, the account is created as `PENDING_GUARDIAN_CONSENT`, a one-time
link (stored hashed, valid seven days) is sent to the guardian, and sign-in is refused until the guardian approves.
Approval writes a consent record against the privacy-notice version; declining disables the account. Students can
export everything (`GET /me/data`) or erase the account (`DELETE /me`), which removes personal fields and uploads
and keeps an anonymised tombstone so the audit trail stays consistent.

## 3. Roles

| Role | Can |
| --- | --- |
| Student | Practise, build and take mocks, upload private papers, see own analytics |
| Reviewer | Everything a student can, plus the review queue, repetition links, source list and system status |
| Admin | Everything a reviewer can, plus source rights, copyright complaints, user roles and the audit log |

## 4. Data model

Primary keys are time-ordered UUIDv7 so inserts stay index-friendly.

| Area | Tables |
| --- | --- |
| Identity | `users`, `refresh_sessions` (family, hash, rotated, revoked), `guardian_consents`, `consent_records`, `outbox_emails` |
| Catalogue | `exams` (marking scheme, demo flag), `subjects`, `chapters` (classification keywords), `papers` (coverage status) |
| Rights | `sources` (rights status, licence, evidence, attribution, expiry), `copyright_complaints` |
| Bank | `questions`, `question_chapters` (weight, verified), `classifications` (every proposal with method and confidence), `solutions`, `similarities`, `bookmarks` |
| Documents | `documents` (bytes, SHA-256, owner), `extracted_questions` (match category and target) |
| Exams | `mocks`, `mock_questions`, `attempts` (deadline, version, device token hash, result), `responses` |
| Platform | `jobs`, `ai_usage`, `ai_cache`, `idempotency_keys`, `audit_log` |

Constraints that encode rules rather than shape:

- A `PRIVATE_UPLOAD` question must have an owner and can never be `PUBLISHED`.
- A partial unique index allows only one in-progress attempt per mock and user.
- `documents` are unique per owner and SHA-256, so uploading the same file twice returns the first analysis.
- A trigger rejects `UPDATE` and `DELETE` on `audit_log`.

## 5. Content rights and withdrawal

A question is publicly visible only when all of these hold at query time:

1. its status is `PUBLISHED`;
2. its origin is not `PRIVATE_UPLOAD`;
3. its source's rights status is one of `PUBLIC_DOMAIN_VERIFIED`, `OPEN_LICENSE_VERIFIED`,
   `OFFICIAL_PERMISSION_VERIFIED`, `COMMERCIAL_LICENSE_VERIFIED` or `ORIGINAL_CONTENT`;
4. the source's permission has not expired.

These checks live in one function (`bank.publicly_visible()`) used by search, question pages, analytics and mock
building. Because visibility is evaluated rather than copied, changing a source to a non-publishable status, letting
it expire, or upholding a copyright complaint removes every affected question from every public path at once. Past
mock results keep the score for such a question but replace its text with a notice. Approval refuses with
`409 Rights not cleared` when the source cannot be published.

## 6. Repetition detection

New questions are compared with every earlier question of the same exam, cheapest layer first:

| Layer | Test | Default threshold |
| --- | --- | --- |
| EXACT | Identical content hash after normalising case, whitespace, punctuation and option order | — |
| NEAR | Jaccard similarity of word 3-shingles after masking every number, same question type | ≥ 0.70 |
| CONCEPT | Share a chapter and Jaccard similarity of content words | ≥ 0.20 |
| RELATED | Share a chapter only; used to explain document matches, never stored as a bank link | — |

The thresholds were set from the measured score distribution of the demo set: the closest unrelated pair scored
0.64 on the NEAR test. Links are stored as `PROPOSED` with the earlier question as `a`; a reviewer confirms,
downgrades (for example NEAR to CONCEPT) or rejects them. Only confirmed EXACT and NEAR links count as repeats in
the question bank, mock filters and analytics.

### Chapter classification

1. **Rules:** chapter keywords from the syllabus; multi-word phrases count for more than single words.
2. **Neighbours:** the chapter of the most similar already-verified question.
3. **Combine:** agreement raises confidence; disagreement lowers it so the reviewer sees the question first.
4. **Model (optional):** only when confidence is below `CLASSIFICATION_REVIEW_THRESHOLD` and the gateway is enabled.

Every proposal is stored with its method, confidence and rationale. Nothing reaches the public bank until a reviewer
approves it with one to three chapters from the exam's own syllabus.

## 7. AI gateway

Business code never imports a vendor SDK. It calls `Gateway.classify()` or `Gateway.explain()`, which:

- sends only question content, never a student's identity, answers or uploads, and quotes it as untrusted data;
- serves repeat requests from `ai_cache`, keyed by task, model, prompt version and input hash;
- meters every call in `ai_usage` and refuses once the monthly token budget is spent;
- opens a per-provider circuit breaker after five consecutive failures, for 60 seconds;
- validates classification output against the exam's real chapter ids. Anything else is stored as a reviewer
  suggestion and never becomes a new syllabus node.

The default provider, `local`, makes no network calls. The `anthropic` adapter uses structured JSON output on
`claude-haiku-5-5` for classification (the schema's chapter field is an enum of real chapter ids) and
`claude-sonnet-5-5` for explanations, with server-side refusal fallbacks enabled. AI explanations are stored and
always labelled as AI-generated and not reviewer-verified.

## 8. Live exam path

The attempt path is deliberately small: it never imports the AI gateway, similarity or document code, and a test
fails the build if it starts to.

- **Server clock.** Starting an attempt stores `deadline = started_at + duration`. Every state response includes
  `server_now`; the client derives its clock offset from it, so a wrong device clock cannot add time.
- **Device token.** Starting returns a one-time device token (stored hashed). Only the holder can save or submit.
  Opening the attempt elsewhere returns it read-only; *take over* issues a new token and the old device becomes
  read-only on its next request.
- **Versioned autosave.** Each answer is a `PUT` carrying the attempt `base_version`. A stale version is refused
  with `409` and the current version, and the client re-reads it and retries. Each save has an `Idempotency-Key`,
  so a retried request after a lost reply is answered from the stored result instead of being applied twice.
- **Offline.** The web client queues saves in order, coalesces repeated edits to one question, retries with
  exponential backoff and jitter, retries on `online` and on regaining focus, and warns before closing a tab with
  unsaved answers.
- **Deadline and grace.** Saves stamped (`client_saved_at`) before the deadline are accepted for 60 seconds after
  it, so answers queued during a network drop at the last minute still count. At zero the client flushes and
  submits; if no client does, the next request after the deadline submits on the server.
- **Submit.** Locks the attempt row, scores it, and stores the full result. Submitting twice returns the same result.

Scoring: MCQ needs the single correct key; MSQ needs exactly the correct set, with no negative marks; NAT accepts
any value in the published range, compared as decimals. A wrong answer costs the question's own negative marks
(zero for MSQ and NAT under GATE rules), and only when the mock has negative marking on.

## 9. Private documents

Uploads are limited to 10 MB and 50 per student. The type is decided from the bytes (PDF magic number or valid
UTF-8 text), not the file name. PDFs are read with pypdf; encrypted or image-only PDFs are rejected with a clear
message. The extractor recognises numbering such as `1.`, `Q2)` and `Question 3:`, inline and line-based options,
and answer lines (`Answer: B`, `Ans: 2.5`, `Answer: A, C`, ranges).

Each extracted question is matched against the public bank with the §6 layers. When the file carries an answer key,
its questions become `PRIVATE_UPLOAD` questions visible only to the owner. A student can turn any combination of
exact repeats, near repeats, same-concept questions and new questions into a private timed mock. Deleting the
document deletes its private questions; past results simply omit them.

## 10. Analytics

Exam analytics use only published questions with reviewer-verified chapter tags, and always return their
completeness: verified papers, questions found against questions expected, classified share and last update. Trends
are marked insufficient below three verified papers or 80% completeness. Student analytics aggregate submitted
attempts by chapter and call a chapter weak or strong only after three attempted questions.

## 11. Background jobs

Jobs are rows in `jobs`, enqueued in the same transaction as the change that needs them, with an optional dedupe key.
Workers claim with `FOR UPDATE SKIP LOCKED` and a five-minute lease, retry with exponential backoff and full jitter,
and mark a job `DEAD` after its last attempt or on a permanent error. Several workers can run side by side.

## 12. Security and privacy

- Security headers on every response (`nosniff`, `DENY` framing, strict referrer policy) and `no-store` on the API.
- Every request carries an `X-Request-Id` that is echoed back for tracing.
- Editorial actions, consent decisions, uploads, erasure and AI generations are written to the append-only audit log.
- Private uploads are never published, shared or sent to a model.
- No analytics scripts, advertising or third-party trackers in the web app.

## 13. Testing

`apps/api/tests` runs against a real PostgreSQL. Each session creates a throwaway database, migrates and seeds it, and
drops it at the end. The suite covers similarity thresholds, scoring edge cases, extraction (including a generated
PDF), classification, the gateway (cache, budget, breaker, invented chapters), auth (rotation, reuse detection,
CSRF, guardian consent, erasure), rights withdrawal, attempts (versions, idempotency, takeover, deadline grace),
the review workflow, documents and analytics. CI also applies the migrations up, down and up again and checks that
the models and migrations match.
