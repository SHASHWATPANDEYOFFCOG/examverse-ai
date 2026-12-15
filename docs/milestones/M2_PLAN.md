# Milestone 2 — Catalogue and question bank: plan

Date: 16 December 2026 · Branch `milestone/2-catalogue` (from `milestone/1-foundation` at `adc6c51`)
Spec: Parts E1–E2, F2 (base), H, I, K1–K3 · ROADMAP M2 · DATABASE_DESIGN §3, §4, §5, §11
Approval: standing approval to run Milestones 1–8 back to back. Pushing milestone branches to the owner's
private repository is approved. Deploying still needs the owner.

## Scope

1. **Migration 0003** (reversible). It creates five schemas:
   - `catalogue`: `exam_categories`, `exams`, `exam_patterns`, `exam_sections`, `question_papers`, `exam_coverage`.
   - `syllabus`: `syllabus_versions`, `subjects`, `chapters`, `topics`, `subtopics`, `exam_syllabus_mappings`, `syllabus_node_mappings`.
   - `rights`: `question_sources`, `content_attributions`.
   - `questions`: `questions`, `question_versions`, `question_options`, `question_answers`, `question_languages`, `question_passages`, `question_assets`, `question_topics`, `question_source_links`.
   - Database enforcement: `rights.source_allows_public`, the id-based public helpers (see DATABASE_DESIGN §11 "As built in migration 0003"), `rights.question_is_displayable`, RLS policies for `app_public_ro`, `rights.v_public_sources`, the locked-version trigger, and the demo quarantine trigger.

   All columns and constraints follow DATABASE_DESIGN.
2. **Domain.** Pydantic discriminated unions for `answer_spec` and keys (`answer_value`) for every question type in DATABASE_DESIGN §4.1, plus a marking-scheme schema. Also a content hash (SHA-256 of normalised stem and options) and coverage computed only from verified records (spec E2).
3. **Public read paths** use a separate `app_public_ro` pool through a `PublicDB` dependency. A route-inventory test fails if any public route touches the read-write pool, and RLS tests connect as `app_public_ro` directly.
4. **Admin APIs.** CRUD for categories, exams, patterns, sections, papers, syllabus versions and trees, sources, and questions. Questions follow the workflow draft → review → approve → publish → withdraw. Editing a published question creates a new version; published versions are locked. Separation of duties:
   - CONTENT_MANAGER writes content and creates sources (always `RIGHTS_UNKNOWN`).
   - QUESTION_REVIEWER approves content.
   - ADMIN or SUPER_ADMIN approves rights, with evidence.

   Every write is versioned and audited, and creating writes take an Idempotency-Key.
5. **Public and student APIs:**
   - `/exams`, `/exams/{slug}` (patterns, papers, public question counts).
   - `/questions`, with cursor pagination and allow-listed filters.
   - `/questions/{id}` without the key.
   - `/questions/{id}/answer` for practice reveal.

   All of them are rights-filtered in SQL and RLS.
6. **Rendering.** Markdown with LaTeX is rendered server-side in Next.js server components with KaTeX (MathML output, `trust: false`; already PASS in the register). It supports a restricted Markdown subset with no raw HTML. Tables come from `TABLE_HTML` assets, sanitised on write with an allow-list. Image assets are served through a storage abstraction: a local-disk backend in development and test, and an S3 backend that stays unverified until object storage runs. Hindi renders under `lang="hi"`. Passages are shared across questions. Origin labels appear everywhere.
7. **UI:**
   - Public: `/exams` and `/exams/[slug]`.
   - Student: `/dashboard/questions` (bank) and `/practice/[questionId]`.
   - Admin: `/admin/exams`, `/admin/syllabus`, `/admin/sources`, `/admin/questions`, `/admin/coverage`.

   Every page has loading, empty, error, disabled and offline states, and is checked at 360, 768 and 1280 px.
8. **Demo seed.** `python -m examverse_api.ops.seed_demo` refuses to run in deployed environments. Every row it writes has `is_demo = true` and shows a visible "Demo data" label. Its source is `EXAMVERSE_ORIGINAL` per ADR-016, marked as demo. Its questions are written for testing and never presented as real PYQs.

## Deliberately not in M2 (and where it goes)

| Item | Goes to | Reason |
| --- | --- | --- |
| `question_provenance` | M3 | It needs `documents.*`; ingestion owns the extraction trail |
| Solutions tables and the solution engine | M4 | ROADMAP puts solutions with the AI and solution engine |
| Bookmarks and notes | M7 | Student workspace milestone |
| Licences, permissions, complaints, takedowns | M3 | Full rights engine |
| Answering and scoring UI for mocks | M6 | Only practice reveal in M2 |
| Image upload security (ClamAV, quarantine) | M3 | Upload security milestone. M2 accepts staff image uploads with magic-byte and size checks only |

## Order of work (each step: schema → API → UI → tests, verified, committed, pushed)

1. Migration 0003 with RLS, plus migration and RLS tests. **Done** (`test_catalogue_rights_db.py`).
2. Domain types and validation, with a test for every question type. **Done** (ADR-039, `test_question_domain.py`).
3. The public pool and public read APIs, the rights matrix and the route inventory. **Done** (`test_public_content_api.py`, `test_public_content_uses_public_pool`, `test_models_match_schema.py`).
4. Admin APIs, the publication workflow and coverage recompute. **Done** (ADR-041, `test_admin_content_api.py`, role table in `test_authorization.py`). Not yet: bulk status changes, asset upload (step 5 with the storage abstraction), solutions and answer-key registration (M4).
5. Rendering components and per-type render tests. **Done** (ADR-042: `RichText`, `QuestionView`, `questions/sanitise.py`; `rich-text.test.tsx`, `question-view.test.tsx`, `test_table_sanitiser.py`). **Changed:** image assets and the storage abstraction move to M3 with the upload-safety pipeline; until then no image can enter the bank, and an image asset row shows its description.
6. Public and student pages, then admin pages.
7. The demo seed.
8. E2E: the responsive matrix on the explorer, bank and question pages; axe; LCP measured.
9. `/verify`, spec-auditor, report.

## Exit tests (ROADMAP)

- Store and render tests for every question type.
- The rights matrix, route inventory and `app_public_ro` RLS tests.
- Coverage computed only from verified records.
- The responsive matrix on the explorer, bank and question pages.
- LCP measured.
