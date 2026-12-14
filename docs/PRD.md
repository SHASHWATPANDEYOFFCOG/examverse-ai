# ExamVerse AI — Product Requirements Document

Status: Milestone 0 draft for owner review · 14 December 2026
Source of truth: `docs/spec/MASTER_SPEC.md` (Parts A–M). This document restates the spec as product
requirements, user journeys and MVP scope. Where the two differ, the spec wins and this file is wrong.

## 1. Product summary

ExamVerse AI is a mobile-first web platform (installable PWA) for Indian competitive-exam preparation. It
turns previous-year questions (PYQs) into a verified, rights-cleared, searchable bank; classifies them against
versioned syllabi with AI under human review; detects repeated questions; runs server-authoritative mock
exams; and shows students analytics built only from verified records, always with completeness metadata.

It must feel like a calm, trustworthy national exam portal with a much better experience, never like a
generic AI dashboard (spec Part H).

## 2. Goals and non-goals

### Goals (MVP)

| # | Goal | Measured by |
| --- | --- | --- |
| G1 | GATE CSE fully supported end to end: catalogue, syllabus, coverage, bank, ingestion, classification, repetition, mocks, analytics | Roadmap exit criteria M2–M7 |
| G2 | No content is public without allowed, unexpired rights | Rights tests on every public read path (TEST_STRATEGY §5) |
| G3 | No acknowledged answer is ever lost | Mock-engine chaos and concurrency tests; SLO "acknowledged answers lost = 0" |
| G4 | Honest analytics: verified records only, completeness shown beside every number | Analytics API contract tests |
| G5 | Under-18 users cannot use the product until a guardian's consent is verified | E2E test: under-18 registration journey |
| G6 | Exams other than GATE CSE can be added by configuration only | M2 test: add a second exam from seed config with no code change |

### Non-goals (MVP)

- Live classes, video lectures, discussion forums, chat, social features, leaderboards across users.
- Payments and subscriptions (the `/pricing` page states the current offer honestly; billing is a later milestone).
- Native iOS/Android apps (the PWA is the mobile app).
- Training or fine-tuning any AI model on user or exam data.
- Publishing any PYQ text before written permission from the exam authority is recorded (see §7).
- Behavioural advertising of any kind.

## 3. Users and roles

Roles are those in spec Part J1. A user can hold several roles (for example a reviewer who also studies).

| Role | Who | Can do | Cannot do |
| --- | --- | --- | --- |
| `STUDENT` | Aspirant, any age (under-18 gated by guardian consent) | Browse public catalogue; practise published questions; build and take mocks; view own results and analytics; bookmarks, notes; private uploads (mode A); offline packs; privacy requests | See unpublished content, other students' data, answer keys of a live attempt |
| `GUARDIAN` | Parent or lawful guardian of an under-18 student | Verify identity, give or withdraw consent, see the consent record, raise privacy requests for the child | See the child's answers or analytics (not needed for consent; minimisation) |
| `QUESTION_REVIEWER` | Subject expert | Work review queues: extraction, classification, similarity links, AI solutions; approve or reject with reasons | Change rights, publish, manage users |
| `CONTENT_MANAGER` | Content operations | Everything a reviewer can, plus upload admin documents (modes B–D), edit questions, manage syllabi and coverage, request publication | Approve rights, change roles, change AI budgets |
| `ADMIN` | Operations lead | Everything above, plus rights approval, takedowns, AI provider/budget configuration, feature flags, user management (not SUPER_ADMIN) | Grant SUPER_ADMIN; edit or delete audit-log entries (ADMIN can read the audit log; all actions, including reads of sensitive records, are logged) |
| `SUPER_ADMIN` | Owner | Everything, including role grants and system settings. TOTP required | Bypass the audit log (append-only, enforced in the database) |

TOTP is mandatory for `SUPER_ADMIN` and `ADMIN`, optional for other staff roles.

## 4. User journeys

Each journey lists the happy path, then the failure behaviour that is part of the requirement.

### J1. Adult student: discover → practise → mock → analytics

1. Lands on `/`, searches "GATE CSE", opens `/exams/gate-cse`.
2. Sees exam information, syllabus overview, **year availability table** (coverage status per year/paper with
   a legend and "last updated" date), and subject breakdown.
3. Registers: email + password, date of birth (age ≥ 18), reads the standalone privacy notice, gives purpose-specific consent.
4. Opens `/dashboard/questions`, filters by subject → chapter → topic, year range and question type. Results are
   server-paginated (cursor). Each question shows origin badge (official PYQ / licensed / expert-verified /
   AI-generated / private upload), exam/year/paper/shift, verification badge, and source attribution.
5. Practises at `/practice/[questionId]`: answers, sees correctness, official key, then solutions in order
   OFFICIAL → LICENSED → EXPERT_VERIFIED → AI_GENERATED, each labelled; AI solutions say "AI-generated, not official".
6. Builds a mock at `/dashboard/mocks` (exam, years, subjects/chapters/topics, difficulty mix, type mix, count,
   duration, marking scheme, source types, repetition category, shuffle where allowed).
7. Takes the mock at `/mock/[mockId]`: server timer, palette, Save & Next, Mark for Review, Clear, section
   navigation, submit confirmation with a summary. Refresh or crash resumes from the server copy.
8. Sees the result at `/mock/[mockId]/result/[attemptId]`: score breakdown, per-question review with correct
   answer, own answer, labelled solutions, time analysis and suggested revision topics.
9. Opens `/dashboard/analytics`: own accuracy and time by subject/chapter/topic, weak topics, progress over time.

Failure behaviour: if the network drops mid-mock, answers queue locally with a visible "N answers waiting to sync"
indicator and sync on reconnect within the mock's grace window; if AI providers or OCR are down, nothing in this
journey changes.

### J2. Under-18 student with guardian consent

1. Enters date of birth showing age < 18. Account is created in state `PENDING_GUARDIAN_CONSENT`; no study data is
   processed (no attempts, analytics, uploads, bookmarks) and no analytics/tracking scripts load.
2. Enters guardian's email or mobile number. The system sends a single-use, time-limited link to `/guardian/consent/[token]`.
3. Guardian verifies: creates/logs into a `GUARDIAN` account, confirms they are an adult using the verification
   method chosen in PRIVACY_AND_DPDP §5 (pending counsel), reads the notice for the child's data and consents per purpose.
4. Consent is recorded (who, when, method, notice version, purposes). The student account becomes `ACTIVE_MINOR`:
   full study features, but tracking, behavioural profiling beyond the student's own learning analytics, and any
   marketing are disabled.
5. Guardian can withdraw consent at any time from `/guardian` (guardian home: linked children, consent status per purpose, withdraw); the child's account returns to restricted state
   and data handling follows the retention schedule.

Failure behaviour: expired or reused link → clear error and "send a new link"; guardian under 18 → refused;
no consent within the configured window (default 14 days) → pending account and its data deleted.

### J3. Content manager: import an official paper (mode B)

1. Uploads the GATE CSE 2024 question paper and answer key at `/admin/ingestion`, selects exam/year/paper/shift
   and the source record (with rights status, evidence and the exact copyright-policy text, URL and date).
2. Pipeline runs (DOCUMENT_PIPELINE): validation, malware scan, checksum/duplicate check, text extraction or OCR,
   layout, formulas, question/option boundaries, answer-key alignment, normalisation, classification, embeddings,
   similarity. Progress is shown per stage; failures show the stage, the error and a retry button.
3. Reviewer opens `/admin/review`: page image on the left with highlighted bounding boxes, extracted question on
   the right; edits, approves or rejects each item.
4. Classification and similarity suggestions are reviewed in their queues.
5. Admin approves rights at `/admin/sources` (only possible with recorded evidence). Only then can approved
   questions be published, and only while the rights stay allowed and unexpired.

Until written permission from the organising institute is recorded, GATE sources stay `PRIVATE_PROCESSING_ONLY`:
the pipeline, coverage dashboard and internal analytics run, nothing is published.

### J4. Reviewer: classification and repetition review

Reviewer filters the queue by reason (low confidence, method disagreement, AI–key disagreement, checker mismatch,
proposed EXACT/NEAR link), opens an item, sees evidence (scores, methods, model id, prompt version), confirms,
corrects or rejects. Every decision is audited and corrections are exported as regression cases.

### J5. Student: private upload (mode A)

Student uploads their own notes PDF at `/dashboard/uploads`. It is processed into private questions visible only
to them, matched against the verified bank (EXACT/NEAR/CONCEPT/RELATED/NO_MATCH, each labelled as unverified
until reviewed), and usable only in private mocks. It is never public, shared or used to seed the bank.
Uploaded document text is never sent to an LLM together with the student's identity.

### J6. Rights holder: copyright complaint and takedown

Rights holder submits the form at `/copyright`. A takedown request is created with a deadline; affected content
moves to `TAKEDOWN_PENDING` (hidden from all public paths immediately), admin reviews evidence and either
restores or removes it. Students who already attempted mocks with that content keep their scores; the content
itself is hidden in their review screens. Every step is audited.

### J7. Data-subject request

Any user (or guardian for a child) requests access, correction, erasure or consent withdrawal at
`/dashboard/privacy`. The request is tracked with a statutory deadline, fulfilled (export as JSON + CSV, or
deletion following the retention schedule), and the requester is notified.

## 5. Functional requirements by area

Requirements keep their spec reference so the spec-auditor can trace them.

| Area | Requirement summary | Spec | Milestone |
| --- | --- | --- | --- |
| Catalogue | Configurable categories, exams, patterns, sections, papers, shifts, sessions, marking rules, languages | B, K1 | M2 |
| Syllabus | Versioned taxonomies subject → chapter → topic → subtopic; mappings across versions | D, E3 | M2 |
| Coverage | Per exam/year/paper/shift status: NOT_AVAILABLE, NOT_YET_IMPORTED, EXTRACTION_FAILED, UNDER_REVIEW, PARTIALLY_AVAILABLE, VERIFIED; dashboard | E2 | M2 (model), M3 (fed by ingestion) |
| Question model | 13 formats from spec E1 (MCQ, MSQ, NAT int/decimal/range/tolerance, assertion–reason, match, matrix match, passage sets, diagram/image/graph/table, case study, fill-in-blanks, true/false, descriptive, coding); typed `answer_spec`; versions; languages; assets with alt text | E1 | M2 |
| Rights | Source records, 10 statuses, publication rules in service layer and DB, expiry, takedown, complaint form, attribution | F2 | M2 (read-path enforcement), M3 (full engine) |
| Ingestion | 17-stage resumable pipeline, provenance, side-by-side review, gold-set accuracy | F1 | M3 |
| AI gateway | Provider interface, OpenAI/Gemini(flagged)/Ollama adapters, routing for 10 tasks, fallback, budgets, cache, metering | F3 | M4 |
| Classification | Rules → embeddings → LLM; taxonomy-constrained; multi-topic weights; review below threshold | E3 | M4 |
| Similarity | EXACT/NEAR/CONCEPT/RELATED/NO_MATCH; layered detection; human verification; document-to-PYQ matching | E5 | M4 |
| Solutions | OFFICIAL/LICENSED/EXPERT_VERIFIED/AI_GENERATED; deterministic NAT checkers; disagreement flags; provisional vs final keys, dropped/bonus questions | E4 | M4 |
| Exam analytics | Verified-only distributions, trends, repetition counts with completeness metadata | G3 | M5 |
| Mock engine | Modes, settings, source rules, server-authoritative attempts, autosave, idempotent submit, recovery, single active device, disconnection policy | G1 | M6 |
| Results | Server scoring, breakdowns, percentile only with a real comparison group (size shown) | G2 | M6 |
| Generation | AI practice questions with similarity scan, deterministic validation, review, label | G4 | M7 |
| Book library | Licensed books only, within licence scope | G5 | M7 (schema in M3) |
| Student workspace | Bookmarks, notes, progress, private uploads, offline packs | D, I2 | M2 (bookmarks/notes), M7 (offline) |
| PWA | Manifest, service worker, offline fallback, update prompt, IndexedDB drafts, sync queue, iOS fallbacks | I2 | M1 (shell), M7 (offline practice) |
| Identity & privacy | Argon2id, refresh rotation with reuse detection, RBAC, TOTP, DOB + guardian consent, consent records, DSRs | J1, J2 | M1 |
| Admin | Dense tables, bulk actions, review screens, ingestion monitor, rights, AI settings, audit history | H | M2–M5 |
| i18n | English and Hindi UI and content; `lang` attribute drives fonts | H, owner decision | M1 (framework), M2 (content) |

## 6. MVP scope: GATE CSE

**In scope**

- Exam catalogue entries for the full launch list (spec Part B) as configuration records with status
  `CATALOGUE_ONLY` (name, category, official site, pattern summary). Only GATE CSE has syllabus, coverage,
  questions and mocks.
- GATE CSE syllabus versions as published by the organising institute (entered by a content manager from the
  official syllabus document, with source reference).
- Coverage records for GATE CSE 2007–2026 (expected papers and sets come from the organising institute's
  downloads page; e.g. 2021 had two sets and is modelled as two papers). Expected counts are entered from the
  official papers, never estimated.
- Ingestion of GATE CSE papers and keys downloaded only from the organising institute's site, processed privately.
- Everything in §5 for that one exam.

**Publication gate.** The product launches with the public bank empty unless the organising institute's written
permission is recorded. In that state, students can still use: private uploads, AI-generated practice questions
(labelled, reviewed), expert-written questions, and demo data (`is_demo = true`, visible "Demo data" label) for
evaluation builds. This is an owner decision to confirm (open question Q1).

**Out of scope for MVP**

- Any exam other than GATE CSE beyond catalogue entries.
- JEE Main/NEET content (rights unclear; large under-18 audience; adds legal load).
- Payments, coupons, referral programmes.
- Push notifications on iOS beyond what installed PWAs on iOS 16.4+ support.
- Coding-question execution sandbox: coding questions are stored, rendered and scored on recorded output/choices
  only; running student code needs a sandbox and is deferred (ADR-021).
- Descriptive/long-answer auto-scoring: stored and rendered; scored by a reviewer or excluded from auto-scoring
  (spec allows "scorable" through a manual or rubric path; ADR-022).
- Real-time proctoring.

## 7. Content and legal constraints (product-level)

- Default rights status `RIGHTS_UNKNOWN`. A government site's copyright policy is evidence, not clearance.
- AI output is never labelled official and is never published without human review.
- No student personal data goes to any LLM provider. Gemini is disabled in production until legal review.
- IT Rules 2026 amendments: AI-generated content is labelled everywhere it appears.
- Legal review is required before commercial launch (checklist in PRIVACY_AND_DPDP §11 and CONTENT_RIGHTS_POLICY §10).

## 8. Information architecture

Routes are those in spec Part K3, plus `/guardian` (guardian home: linked children, consent status, withdrawal; added because spec J2 requires withdrawal and K3 has only the consent-token page). Navigation groups:

- **Public:** Home · Exams · Features · Pricing · About · Contact · Sign in / Register. Footer: Privacy · Terms ·
  Copyright & takedown · Grievance officer.
- **Student (`/dashboard`):** Overview · Exams · Questions · Practice · Mocks · Analytics · Bookmarks · History ·
  Uploads · Offline · Profile · Privacy.
- **Admin (`/admin`):** Overview · Content (Exams, Syllabus, Questions, Coverage) · Ingestion (Ingestion, Review) ·
  AI (Classification, Similarity, Solutions, AI settings) · Rights (Sources, Licences, Takedowns) · People
  (Users) · Audit logs.

Mobile: public pages use a compact header with a menu sheet; the student app uses a bottom navigation bar with
five destinations (Home, Questions, Mocks, Analytics, More); admin is usable on tablet and desktop, and on mobile
shows read-only lists with a notice that review work needs a larger screen.

## 9. Success metrics (instrumented, never fabricated)

Measured only for adult users who consented to analytics; never for under-18 accounts.

- Activation: % of new verified accounts that complete one practice question within 7 days.
- Mock completion rate and autosave success rate (also an SLO).
- Review throughput: items reviewed per reviewer-hour; extraction accuracy on the gold set.
- Data honesty: % of analytics responses that include completeness metadata (target 100%, enforced by contract tests).

## 10. Open questions for the owner

See `PROGRESS.md` §Open questions; the PRD-specific ones are Q1 (launch with empty public bank) and Q6
(whether coding-question execution is needed before launch).
