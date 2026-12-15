# ExamVerse AI — Database design

Status: Milestone 0 draft · 14 December 2026 · Spec Parts K1, E, F, G, J
Engine: **PostgreSQL 18** with **pgvector 1.0.0** (spec minimum is 17 / 0.8; versions verified in DEPENDENCY_REGISTER).
The design uses only pgvector ≥ 0.8 features so a managed host with an older pgvector still works.

The DDL below is a **design notation**, not the migration code. Migrations are written in Alembic in the milestone
listed in §12, and must match this document (or this document is updated in the same commit).

## 1. Conventions

| Rule | Detail |
| --- | --- |
| Primary keys | `id uuid PRIMARY KEY DEFAULT uuidv7()`. The application normally generates the UUIDv7 itself (`uuid-utils` on Python 3.13) so ids are known before insert; the PostgreSQL 18 native `uuidv7()` default covers SQL-side inserts (seeds, migrations) |
| Timestamps | `created_at timestamptz NOT NULL DEFAULT now()`, `updated_at timestamptz NOT NULL DEFAULT now()` (trigger-maintained), `created_by uuid NULL REFERENCES users(id)` on every table written by staff. Abbreviated below as **`[audit cols]`** |
| Soft delete | `deleted_at timestamptz NULL` where history matters (marked **`[soft]`**). Partial unique indexes use `WHERE deleted_at IS NULL` |
| Optimistic concurrency | `version integer NOT NULL DEFAULT 1` on every row edited through the API (marked **`[ver]`**); updates use `WHERE id = $1 AND version = $2`, exposed as `ETag` |
| Demo data | `is_demo boolean NOT NULL DEFAULT false` on content tables (marked **`[demo]`**). Demo rows are excluded from analytics and coverage and always rendered with a "Demo data" label |
| Enums | PostgreSQL `CHECK (col IN (...))` on `text` columns, not native enum types (cheaper to extend with expand/contract). Mirrored as Python `StrEnum` |
| JSONB | Only for type-specific `answer_spec`/`response_payload` (validated by Pydantic discriminated unions), raw extraction output, and structured AI evidence. Every JSONB column has a `schema_version smallint` sibling |
| Money | `numeric(12,4)` with an explicit currency column |
| Text search | `tsvector` generated columns with `simple` config + `pg_trgm` for fuzzy titles; Hindi uses `simple` (no stemming) |
| Schemas | One PostgreSQL schema per module (`identity`, `catalogue`, `syllabus`, `questions`, `rights`, `documents`, `ai`, `similarity`, `solutions`, `review`, `mocks`, `attempts`, `analytics`, `workspace`, `platform`). Table names below omit the schema prefix |
| Indexes | Every foreign key is indexed. Every filter/sort exposed by an API has an index listed here |

### Database roles

| Role | Used by | Grants |
| --- | --- | --- |
| `examverse_owner` | Alembic migrations only | Owns all objects |
| `app_rw` | `api` (non-public paths), workers | DML on all module tables except: `platform.audit_logs` INSERT/SELECT only |
| `app_public_ro` | Every public read path (anonymous and student browsing of the shared bank, sitemaps, public exports) | SELECT on public views only; **row-level security enforced** on base tables (§11) |
| `app_exam` | `exam` pool | SELECT on mock snapshots, question versions, options, answers, assets; DML on `attempts.*`; INSERT on `platform.audit_logs`, `platform.outbox_events`; EXECUTE on `rights.question_is_displayable(uuid)` (SECURITY DEFINER, read-only) for delivery-time rights re-checks. Nothing else |
| | | **Open for M5:** the audit hash chain reads the previous row's hash before each insert, which needs SELECT on `platform.audit_logs`. Options: give `app_exam` SELECT on the hash column only, or have the exam path append through a SECURITY DEFINER function. Decide in M5, with an ADR, before attempts write audit rows |
| `app_readonly_analytics` | Analytics snapshot jobs | SELECT on verified-record views |

The four `app_*` roles are `NOLOGIN` group roles created by the migration. Services connect as login roles
(`examverse_app` → `app_rw`, `examverse_exam` → `app_exam`) that the operator creates with their own passwords;
`python -m examverse_api.ops.grants` (run by the Compose `migrate` service after Alembic) grants the group memberships
listed in `EXAMVERSE_DB_LOGIN_GRANTS` and refuses unknown groups or malformed role names.

## 2. Identity and privacy (`identity`)

```mermaid
erDiagram
  users ||--o{ user_roles : has
  roles ||--o{ user_roles : grants
  users ||--o{ user_sessions : has
  users ||--o{ user_devices : uses
  users ||--o{ consent_records : gives
  privacy_notices ||--o{ consent_records : "version consented"
  users ||--o{ guardians : "child of"
  guardians ||--o{ guardian_verifications : verified_by
  users ||--o{ data_subject_requests : raises
```

```sql
users (
  id uuid PK,
  email citext NULL UNIQUE (WHERE deleted_at IS NULL),
  email_verified_at timestamptz NULL,
  phone_e164 text NULL UNIQUE (WHERE deleted_at IS NULL),      -- optional; guardians may use phone
  password_hash text NULL,                                     -- Argon2id PHC string; NULL for invite-only accounts
  display_name text NOT NULL CHECK (char_length(display_name) BETWEEN 1 AND 80),
  date_of_birth date NULL,                                     -- required for STUDENT; never sent to LLMs
  age_band text NOT NULL CHECK (age_band IN ('UNKNOWN','MINOR','ADULT')),
  account_state text NOT NULL CHECK (account_state IN
    ('PENDING_EMAIL','PENDING_GUARDIAN_CONSENT','ACTIVE','ACTIVE_MINOR','RESTRICTED','SUSPENDED','PENDING_DELETION','DELETED')),
  preferred_language text NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en','hi')),
  ui_preferences jsonb NOT NULL DEFAULT '{}',                  -- font size, density, theme; schema_version
  totp_secret_enc bytea NULL,                                  -- encrypted with app KMS key
  totp_enabled_at timestamptz NULL,
  totp_last_step bigint NULL,                                  -- last accepted TOTP time step: a code is never accepted twice
  failed_login_count smallint NOT NULL DEFAULT 0,
  locked_until timestamptz NULL,
  last_active_at timestamptz NULL,                             -- drives inactive-account retention
  [audit cols] [soft] [ver]
)
INDEX users_state_idx (account_state); INDEX users_last_active_idx (last_active_at) WHERE deleted_at IS NULL

roles (
  id uuid PK,
  code text NOT NULL UNIQUE CHECK (code IN ('SUPER_ADMIN','ADMIN','CONTENT_MANAGER','QUESTION_REVIEWER','STUDENT','GUARDIAN')),
  description text NOT NULL,
  requires_totp boolean NOT NULL                               -- true for SUPER_ADMIN, ADMIN
)

user_roles (
  user_id uuid NOT NULL FK users ON DELETE CASCADE,
  role_id uuid NOT NULL FK roles,
  granted_by uuid NULL FK users, granted_at timestamptz NOT NULL DEFAULT now(),
  revoked_at timestamptz NULL,
  PRIMARY KEY (user_id, role_id)
)
INDEX user_roles_role_idx (role_id) WHERE revoked_at IS NULL

user_sessions (                                                -- one row per refresh-token family
  id uuid PK,
  user_id uuid NOT NULL FK users ON DELETE CASCADE,
  device_id uuid NULL FK user_devices,
  refresh_token_hash bytea NOT NULL UNIQUE,                    -- SHA-256 of current refresh token
  previous_token_hash bytea NULL,                              -- for reuse detection
  family_id uuid NOT NULL,
  rotated_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,                             -- absolute lifetime
  idle_expires_at timestamptz NOT NULL,
  amr jsonb NOT NULL DEFAULT '["pwd"]',                       -- authentication methods ('pwd', 'otp'); staff tools need 'otp'
  revoked_at timestamptz NULL, revoke_reason text NULL CHECK (revoke_reason IN ('LOGOUT','USER','REUSE_DETECTED','ADMIN','PASSWORD_CHANGE','SESSION_LIMIT','EXPIRED')),
  ip_hash bytea NULL, user_agent_summary text NULL,            -- hashed IP; UA reduced to browser+OS
  created_at timestamptz NOT NULL DEFAULT now()
)
INDEX (user_id) WHERE revoked_at IS NULL; INDEX (family_id); INDEX (previous_token_hash)

user_devices (
  id uuid PK, user_id uuid NOT NULL FK users ON DELETE CASCADE,
  device_label text NOT NULL, platform text NOT NULL CHECK (platform IN ('ANDROID','IOS','WINDOWS','MACOS','LINUX','OTHER')),
  first_seen_at timestamptz NOT NULL, last_seen_at timestamptz NOT NULL,
  push_subscription_enc bytea NULL
)
INDEX (user_id)

guardians (                                                    -- link between a minor and a guardian account
  id uuid PK,
  child_user_id uuid NOT NULL FK users,
  guardian_user_id uuid NULL FK users,                         -- set once the guardian registers
  contact_email citext NULL, contact_phone_e164 text NULL,
  CHECK (contact_email IS NOT NULL OR contact_phone_e164 IS NOT NULL),
  relationship text NOT NULL CHECK (relationship IN ('PARENT','LEGAL_GUARDIAN')),
  status text NOT NULL CHECK (status IN ('INVITED','VERIFYING','VERIFIED','CONSENT_GIVEN','CONSENT_WITHDRAWN','REJECTED','EXPIRED')),
  invite_token_hash bytea NULL UNIQUE, invite_expires_at timestamptz NULL,
  [audit cols] [ver]
)
UNIQUE (child_user_id) WHERE status IN ('INVITED','VERIFYING','VERIFIED','CONSENT_GIVEN'); INDEX (guardian_user_id)

guardian_verifications (
  id uuid PK, guardian_id uuid NOT NULL FK guardians,
  method text NOT NULL CHECK (method IN ('EXISTING_VERIFIED_ADULT_ACCOUNT','DIGILOCKER_AGE_TOKEN','VIRTUAL_TOKEN_PROVIDER','MANUAL_DOCUMENT_REVIEW')),
  outcome text NOT NULL CHECK (outcome IN ('PENDING','PASSED','FAILED')),
  evidence_ref text NULL,                                      -- provider token id or storage key; never raw ID numbers
  verified_by uuid NULL FK users, verified_at timestamptz NULL,
  created_at timestamptz NOT NULL DEFAULT now()
)
INDEX (guardian_id)

privacy_notices (
  id uuid PK, notice_type text NOT NULL CHECK (notice_type IN ('GENERAL','CHILD_GUARDIAN','COOKIE','AI_PROCESSING')),
  language text NOT NULL CHECK (language IN ('en','hi')), version text NOT NULL,
  body_markdown text NOT NULL, effective_from timestamptz NOT NULL, retired_at timestamptz NULL,
  [audit cols],
  UNIQUE (notice_type, language, version)
)

consent_records (                                              -- append-only; withdrawal is a new row
  id uuid PK,
  data_principal_user_id uuid NOT NULL FK users,               -- whose data
  given_by_user_id uuid NOT NULL FK users,                     -- self, or guardian for a minor
  guardian_id uuid NULL FK guardians,
  purpose text NOT NULL CHECK (purpose IN ('ACCOUNT','LEARNING_ANALYTICS','PRODUCT_ANALYTICS','EMAIL_UPDATES','PRIVATE_UPLOAD_PROCESSING','AI_EXPLANATIONS')),
  action text NOT NULL CHECK (action IN ('GRANT','WITHDRAW')),
  notice_id uuid NOT NULL FK privacy_notices,
  method text NOT NULL CHECK (method IN ('CHECKBOX','GUARDIAN_FLOW','SETTINGS_PAGE','ADMIN_ON_REQUEST')),
  created_at timestamptz NOT NULL DEFAULT now()
)
INDEX (data_principal_user_id, purpose, created_at DESC)

data_subject_requests (
  id uuid PK, user_id uuid NOT NULL FK users, requested_by_user_id uuid NOT NULL FK users,
  request_type text NOT NULL CHECK (request_type IN ('ACCESS','CORRECTION','ERASURE','CONSENT_WITHDRAWAL','GRIEVANCE','NOMINATION')),
  status text NOT NULL CHECK (status IN ('RECEIVED','VERIFYING','IN_PROGRESS','COMPLETED','REJECTED')),
  details text NULL, due_at timestamptz NOT NULL, completed_at timestamptz NULL,
  export_object_key text NULL, rejection_reason text NULL, handled_by uuid NULL FK users,
  [audit cols] [ver]
)
INDEX (status, due_at); INDEX (user_id)
```

## 3. Catalogue and syllabus (`catalogue`, `syllabus`)

```mermaid
erDiagram
  exam_categories ||--o{ exams : contains
  exams ||--o{ exam_patterns : "has versions"
  exam_patterns ||--o{ exam_sections : defines
  exams ||--o{ question_papers : publishes
  question_papers ||--o{ exam_coverage : "tracked by"
  exams ||--o{ exam_syllabus_mappings : uses
  syllabus_versions ||--o{ exam_syllabus_mappings : "mapped to"
  syllabus_versions ||--o{ subjects : contains
  subjects ||--o{ chapters : contains
  chapters ||--o{ topics : contains
  topics ||--o{ subtopics : contains
```

```sql
exam_categories (id uuid PK, slug text UNIQUE NOT NULL, name_en text NOT NULL, name_hi text NULL,
  parent_id uuid NULL FK exam_categories, sort_order int NOT NULL DEFAULT 0, [audit cols] [soft] [ver])

exams (
  id uuid PK, category_id uuid NOT NULL FK exam_categories,
  slug text NOT NULL UNIQUE,                                   -- 'gate-cse'
  name_en text NOT NULL, name_hi text NULL, short_name text NOT NULL,
  conducting_body text NOT NULL, official_url text NULL,
  support_level text NOT NULL CHECK (support_level IN ('CATALOGUE_ONLY','PARTIAL','FULL')),
  languages text[] NOT NULL DEFAULT '{en}',
  likely_under_18_audience boolean NOT NULL DEFAULT false,     -- used by AI routing (provider terms)
  description_md text NULL, [demo] [audit cols] [soft] [ver]
)
INDEX (category_id); INDEX (support_level)

exam_patterns (                                                -- official pattern + marking scheme, versioned by year range
  id uuid PK, exam_id uuid NOT NULL FK exams,
  valid_from_year smallint NOT NULL, valid_to_year smallint NULL,
  duration_minutes smallint NOT NULL CHECK (duration_minutes > 0),
  total_marks numeric(7,2) NOT NULL,
  official_marking_scheme jsonb NOT NULL,                      -- per question type: correct, wrong, unattempted, partial rules
  marking_scheme_schema_version smallint NOT NULL,
  source_reference text NOT NULL,                              -- where the scheme was published
  [audit cols] [ver],
  EXCLUDE USING gist (exam_id WITH =, int4range(valid_from_year, coalesce(valid_to_year, 9999), '[]') WITH &&)
)

exam_sections (id uuid PK, pattern_id uuid NOT NULL FK exam_patterns, code text NOT NULL, name_en text NOT NULL,
  name_hi text NULL, sort_order int NOT NULL, question_count smallint NULL, marks numeric(7,2) NULL,
  time_limit_minutes smallint NULL, UNIQUE (pattern_id, code))

question_papers (
  id uuid PK, exam_id uuid NOT NULL FK exams, pattern_id uuid NULL FK exam_patterns,
  year smallint NOT NULL CHECK (year BETWEEN 1950 AND 2100),
  paper_code text NOT NULL,                                    -- 'CS', 'CS1', 'CS2'
  shift text NULL, session text NULL, set_label text NULL,     -- GATE CSE 2021 sets → two rows
  exam_date date NULL, language text NOT NULL DEFAULT 'en',
  expected_question_count smallint NULL,                       -- entered from the official paper, never estimated
  expected_marks numeric(7,2) NULL,
  official_paper_source_id uuid NULL FK rights.question_sources,
  official_key_status text NOT NULL DEFAULT 'NONE' CHECK (official_key_status IN ('NONE','PROVISIONAL','FINAL')),
  [demo] [audit cols] [soft] [ver],
  UNIQUE (exam_id, year, paper_code, coalesce(shift,''), coalesce(session,''), coalesce(set_label,''))  -- expression unique index
)
INDEX (exam_id, year DESC)

exam_coverage (                                                -- one row per paper (and optionally per subject)
  id uuid PK, exam_id uuid NOT NULL FK exams, paper_id uuid NOT NULL FK question_papers,
  subject_id uuid NULL FK syllabus.subjects,
  status text NOT NULL CHECK (status IN ('NOT_AVAILABLE','NOT_YET_IMPORTED','EXTRACTION_FAILED','UNDER_REVIEW','PARTIALLY_AVAILABLE','VERIFIED')),
  questions_expected smallint NULL, questions_extracted smallint NOT NULL DEFAULT 0,
  questions_verified smallint NOT NULL DEFAULT 0,
  official_answers_count smallint NOT NULL DEFAULT 0, official_solutions_count smallint NOT NULL DEFAULT 0,
  missing_notes text NULL, last_recomputed_at timestamptz NOT NULL,
  [audit cols] [ver],
  UNIQUE (paper_id, coalesce(subject_id, '00000000-0000-0000-0000-000000000000'))
  CHECK (status <> 'VERIFIED' OR (questions_expected IS NOT NULL AND questions_verified = questions_expected))
)
INDEX (exam_id, status)

syllabus_versions (id uuid PK, slug text UNIQUE NOT NULL, title text NOT NULL, effective_from_year smallint NOT NULL,
  effective_to_year smallint NULL, source_reference text NOT NULL, status text NOT NULL CHECK (status IN ('DRAFT','ACTIVE','RETIRED')),
  [audit cols] [ver])
subjects  (id uuid PK, syllabus_version_id uuid NOT NULL FK syllabus_versions, code text NOT NULL, name_en text NOT NULL, name_hi text NULL, sort_order int NOT NULL, UNIQUE (syllabus_version_id, code))
chapters  (id uuid PK, subject_id uuid NOT NULL FK subjects, code text NOT NULL, name_en text NOT NULL, name_hi text NULL, sort_order int NOT NULL, UNIQUE (subject_id, code))
topics    (id uuid PK, chapter_id uuid NOT NULL FK chapters, code text NOT NULL, name_en text NOT NULL, name_hi text NULL, sort_order int NOT NULL, UNIQUE (chapter_id, code))
subtopics (id uuid PK, topic_id uuid NOT NULL FK topics, code text NOT NULL, name_en text NOT NULL, name_hi text NULL, sort_order int NOT NULL, UNIQUE (topic_id, code))
-- Each node also carries [audit cols] [ver] and a stable `node_key text` (e.g. 'gate-cse/os/cpu-scheduling/round-robin') unique per version.

exam_syllabus_mappings (id uuid PK, exam_id uuid NOT NULL FK exams, syllabus_version_id uuid NOT NULL FK syllabus_versions,
  is_active boolean NOT NULL, UNIQUE (exam_id) WHERE is_active)

syllabus_node_mappings (                                       -- cross-version mapping (spec D: "mappings across versions")
  id uuid PK, from_node_type text NOT NULL CHECK (from_node_type IN ('SUBJECT','CHAPTER','TOPIC','SUBTOPIC')),
  from_node_id uuid NOT NULL, to_node_type text NOT NULL, to_node_id uuid NOT NULL,
  relation text NOT NULL CHECK (relation IN ('SAME','RENAMED','SPLIT_INTO','MERGED_INTO','REMOVED')),
  [audit cols], UNIQUE (from_node_id, to_node_id)
)
```

## 4. Question bank (`questions`)

```mermaid
erDiagram
  questions ||--o{ question_versions : "has versions"
  question_versions ||--o{ question_options : has
  question_versions ||--o{ question_answers : has
  question_versions ||--o{ question_languages : "translated as"
  questions }o--o| question_passages : "belongs to"
  questions ||--o{ question_assets : uses
  questions ||--o{ question_topics : "classified as"
  questions ||--o{ question_source_links : "sourced from"
  questions ||--o{ question_provenance : "extracted from"
  question_papers ||--o{ questions : contains
```

```sql
questions (                                                    -- stable identity; content lives in versions
  id uuid PK,
  exam_id uuid NOT NULL FK catalogue.exams,
  paper_id uuid NULL FK catalogue.question_papers,             -- NULL for non-PYQ content
  question_number text NULL,                                   -- as printed ('Q.27')
  section_id uuid NULL FK catalogue.exam_sections,
  passage_id uuid NULL FK question_passages,
  question_type text NOT NULL CHECK (question_type IN ('MCQ','MSQ','NAT','ASSERTION_REASON','MATCH','MATRIX_MATCH',
    'PASSAGE_SET_ITEM','CASE_STUDY_ITEM','FILL_BLANK','TRUE_FALSE','DESCRIPTIVE','CODING')),
  presentation_tags text[] NOT NULL DEFAULT '{}',              -- 'DIAGRAM','IMAGE','GRAPH','TABLE' (spec lists these as formats; they modify presentation, not scoring)
  origin text NOT NULL CHECK (origin IN ('OFFICIAL_PYQ','LICENSED','EXPERT_VERIFIED','AI_GENERATED','PRIVATE_UPLOAD')),
  visibility_scope text NOT NULL CHECK (visibility_scope IN ('BANK','ADMIN_PRIVATE','OWNER_PRIVATE')),
  owner_user_id uuid NULL FK identity.users,                   -- required when OWNER_PRIVATE
  CHECK ((visibility_scope = 'OWNER_PRIVATE') = (owner_user_id IS NOT NULL)),
  CHECK (origin <> 'PRIVATE_UPLOAD' OR visibility_scope = 'OWNER_PRIVATE'),
  publication_status text NOT NULL DEFAULT 'DRAFT' CHECK (publication_status IN ('DRAFT','IN_REVIEW','APPROVED','PUBLISHED','WITHDRAWN','DROPPED_BY_AUTHORITY')),
  CHECK (publication_status <> 'PUBLISHED' OR visibility_scope = 'BANK'),
  verification_status text NOT NULL DEFAULT 'UNVERIFIED' CHECK (verification_status IN ('UNVERIFIED','VERIFIED','REJECTED')),
  current_version_id uuid NULL FK question_versions DEFERRABLE INITIALLY DEFERRED,
  published_version_id uuid NULL FK question_versions,
  difficulty text NULL CHECK (difficulty IN ('EASY','MEDIUM','HARD')),  -- reviewer-approved only
  marks numeric(5,2) NULL, negative_marks numeric(5,2) NULL,  -- as printed; scoring uses pattern/mock schemes
  is_bonus boolean NOT NULL DEFAULT false,                     -- authority marked bonus
  published_at timestamptz NULL, published_by uuid NULL FK identity.users,
  [demo] [audit cols] [soft] [ver]
)
UNIQUE (paper_id, question_number) WHERE paper_id IS NOT NULL AND deleted_at IS NULL
INDEX (exam_id, publication_status); INDEX (paper_id); INDEX (owner_user_id) WHERE owner_user_id IS NOT NULL
INDEX (question_type); INDEX (origin)

question_versions (                                            -- immutable once referenced by a mock or published
  id uuid PK, question_id uuid NOT NULL FK questions,
  version_no int NOT NULL,
  original_language text NOT NULL CHECK (original_language IN ('en','hi')),
  stem_markdown text NOT NULL,                                 -- Markdown + LaTeX ($...$), sanitised on render
  original_format_payload jsonb NULL,                          -- exact published layout data (spec E1 "original format")
  answer_spec jsonb NOT NULL,                                  -- discriminated by question_type (§4.1)
  answer_spec_schema_version smallint NOT NULL,
  content_hash bytea NOT NULL,                                 -- SHA-256 of normalised stem+options (EXACT detection)
  change_reason text NULL, is_locked boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(), created_by uuid NULL FK identity.users,
  UNIQUE (question_id, version_no)
)
INDEX (content_hash)

question_options (id uuid PK, question_version_id uuid NOT NULL FK question_versions ON DELETE CASCADE,
  label text NOT NULL,                                         -- 'A','B','(i)','P' — any count, never assumes four
  side text NULL CHECK (side IN ('LEFT','RIGHT')),             -- for MATCH / MATRIX_MATCH columns
  body_markdown text NOT NULL, sort_order int NOT NULL,
  UNIQUE (question_version_id, side, label))

question_answers (                                             -- official and alternative keys per version
  id uuid PK, question_version_id uuid NOT NULL FK question_versions,
  key_kind text NOT NULL CHECK (key_kind IN ('OFFICIAL_PROVISIONAL','OFFICIAL_FINAL','LICENSED','EXPERT')),
  answer_value jsonb NOT NULL,                                 -- same discriminated union family as answer_spec
  schema_version smallint NOT NULL,
  source_id uuid NULL FK rights.question_sources,
  is_authoritative boolean NOT NULL,                           -- the key scoring uses; at most one per version
  [audit cols],
  UNIQUE (question_version_id) WHERE is_authoritative
)

question_languages (id uuid PK, question_version_id uuid NOT NULL FK question_versions ON DELETE CASCADE,
  language text NOT NULL CHECK (language IN ('en','hi')), stem_markdown text NOT NULL,
  options_markdown jsonb NOT NULL,                             -- {option_id: text}
  is_original boolean NOT NULL, translation_origin text NOT NULL CHECK (translation_origin IN ('OFFICIAL','HUMAN','AI_REVIEWED')),
  UNIQUE (question_version_id, language))

question_passages (id uuid PK, exam_id uuid NOT NULL FK catalogue.exams, title text NULL, body_markdown text NOT NULL,
  original_language text NOT NULL, visibility_scope text NOT NULL, owner_user_id uuid NULL, [demo] [audit cols] [soft] [ver])

question_assets (
  id uuid PK, question_id uuid NULL FK questions, passage_id uuid NULL FK question_passages,
  CHECK (question_id IS NOT NULL OR passage_id IS NOT NULL),
  kind text NOT NULL CHECK (kind IN ('IMAGE','DIAGRAM','GRAPH','TABLE_IMAGE','TABLE_HTML')),
  object_key text NULL,                                        -- private bucket; served via signed URL or public bucket copy when cleared
  table_html text NULL,                                        -- sanitised allow-list HTML for tables
  alt_text_en text NOT NULL, alt_text_hi text NULL,            -- required; accessibility
  width_px int NULL, height_px int NULL, perceptual_hash bytea NULL,
  source_id uuid NULL FK rights.question_sources, [audit cols]
)
INDEX (question_id); INDEX (perceptual_hash)

question_topics (                                              -- many-to-many with weights (spec E3)
  question_id uuid NOT NULL FK questions ON DELETE CASCADE,
  node_type text NOT NULL CHECK (node_type IN ('SUBJECT','CHAPTER','TOPIC','SUBTOPIC')),
  node_id uuid NOT NULL,
  weight numeric(4,3) NOT NULL CHECK (weight > 0 AND weight <= 1),
  status text NOT NULL CHECK (status IN ('SUGGESTED','APPROVED','REJECTED')),
  classification_id uuid NULL,                                  -- FK to ai.ai_classifications added in the M4 migration
  approved_by uuid NULL FK identity.users, approved_at timestamptz NULL,
  PRIMARY KEY (question_id, node_type, node_id)
)
INDEX (node_type, node_id) WHERE status = 'APPROVED'

question_source_links (question_id uuid NOT NULL FK questions, source_id uuid NOT NULL FK rights.question_sources,
  contribution text NOT NULL CHECK (contribution IN ('STEM','OPTIONS','ANSWER_KEY','ASSETS','TRANSLATION')),
  page_reference text NULL, PRIMARY KEY (question_id, source_id, contribution))
INDEX (source_id)

question_provenance (                                          -- extraction trail; never deleted
  id uuid PK, question_id uuid NOT NULL FK questions, question_version_id uuid NULL FK question_versions,
  document_id uuid NOT NULL FK documents.document_uploads, page_id uuid NOT NULL FK documents.document_pages,
  extracted_question_id uuid NULL FK documents.document_extracted_questions,
  bounding_boxes jsonb NOT NULL,                               -- [{page, x0,y0,x1,y1, role:'STEM'|'OPTION_A'|...}] in PDF points
  ocr_engine text NULL, ocr_engine_version text NULL, ocr_confidence numeric(4,3) NULL,
  extraction_method text NOT NULL CHECK (extraction_method IN ('TEXT_LAYER','OCR','MANUAL','LLM_ASSISTED')),
  created_at timestamptz NOT NULL DEFAULT now()
)
INDEX (question_id); INDEX (document_id)
```

### 4.1 `answer_spec` / `answer_value` / `response_payload` (Pydantic discriminated unions)

| `question_type` | `answer_spec` (question definition) | Key (`answer_value`) | Student `response_payload` |
| --- | --- | --- | --- |
| MCQ | `{option_ids[]}` | `{correct_option_ids[1..n]}` (n>1 only when authority accepts several) | `{option_id}` |
| MSQ | `{option_ids[], min_select?, max_select?}` | `{correct_option_ids[]}` | `{option_ids[]}` |
| NAT | `{value_kind: INTEGER\|DECIMAL, unit?, decimals?}` | `{accepted: [{exact}\|{min,max}\|{value,abs_tol}\|{value,rel_tol}]}` | `{value: string}` (parsed as Decimal) |
| ASSERTION_REASON | `{option_ids[]}` (standard A–D/E options stored as options) | `{correct_option_ids[]}` | `{option_id}` |
| MATCH | `{left_ids[], right_ids[], one_to_one: bool}` | `{pairs: {left_id: [right_id]}}` | `{pairs}` |
| MATRIX_MATCH | `{rows[], cols[]}` | `{cells: {row_id: [col_id]}}` | `{cells}` |
| PASSAGE_SET_ITEM / CASE_STUDY_ITEM | inner type + its spec | inner key | inner payload |
| FILL_BLANK | `{blanks: [{id, kind: TEXT\|NUMBER}]}` | `{blanks: {id: {accepted_text[] \| numeric rule}}}` (case/whitespace normalisation flags) | `{blanks: {id: value}}` |
| TRUE_FALSE | `{}` | `{value: bool}` | `{value: bool}` |
| DESCRIPTIVE | `{word_limit?, rubric_id?}` | `{model_answer_md?, rubric?}` | `{text}` — scored by reviewer/rubric, excluded from auto-score (ADR-022) |
| CODING | `{language_options[], starter_code?}` | `{expected_output?\|correct_option_ids?}` | `{code, language}` or choice; execution sandbox deferred (ADR-021) |

As built (ADR-039): options are named by **label** within a version, not by option id; field names are in
`examverse_api/questions/types.py` (`option_labels`, `correct`, `accepted` rules `EXACT`/`RANGE`/`ABS_TOL`/`REL_TOL`).

Marking rules live in the exam pattern (`official_marking_scheme`) or the mock (`mock_tests.marking_scheme`), never
in code. Example rule set per type: `{correct: +2, wrong: -0.66, unattempted: 0, partial: {mode: NONE|PER_CORRECT_IF_NO_WRONG|PROPORTIONAL}}`.

## 5. Sources and rights (`rights`)

```mermaid
erDiagram
  question_sources ||--o{ content_licenses : "licensed by"
  question_sources ||--o{ content_permissions : "permitted by"
  question_sources ||--o{ content_attributions : "attributed as"
  question_sources ||--o{ book_licenses : "book terms"
  question_sources ||--o{ question_source_links : "backs (questions)"
  question_sources ||--o{ takedown_requests : "subject of"
  copyright_complaints ||--o{ takedown_requests : "leads to"
  document_uploads |o--o{ question_sources : "evidence for"
  users ||--o{ content_review_history : "acted"
```

```sql
question_sources (
  id uuid PK, source_kind text NOT NULL CHECK (source_kind IN ('EXAM_AUTHORITY','PUBLISHER_BOOK','OPEN_LICENSED','PUBLIC_DOMAIN','EXAMVERSE_ORIGINAL','STUDENT_UPLOAD','OTHER')),
  name text NOT NULL, content_owner text NULL, author text NULL, publisher text NULL,
  owner_contact_name text NULL, owner_contact_email citext NULL, owner_contact_address text NULL,  -- rights-holder contact (spec F2)
  official_url text NULL, source_document_id uuid NULL FK documents.document_uploads,
  isbn text NULL, publication_date date NULL,
  copyright_status text NULL,                                   -- free text as stated by owner
  licence_name text NULL, licence_url text NULL, licence_version text NULL,
  permission_document_key text NULL,                            -- evidence in object storage
  site_policy_text text NULL, site_policy_url text NULL, site_policy_captured_at timestamptz NULL,
  allows_commercial_use boolean NOT NULL DEFAULT false, allows_public_display boolean NOT NULL DEFAULT false,
  allows_redistribution boolean NOT NULL DEFAULT false, allows_ai_processing boolean NOT NULL DEFAULT false,
  allows_derivatives boolean NOT NULL DEFAULT false,
  geographic_scope text[] NOT NULL DEFAULT '{}',               -- ISO country codes; '{}' = none granted
  attribution_text text NULL,
  rights_status text NOT NULL DEFAULT 'RIGHTS_UNKNOWN' CHECK (rights_status IN ('PUBLIC_DOMAIN_VERIFIED','OPEN_LICENSE_VERIFIED',
    'OFFICIAL_PERMISSION_VERIFIED','COMMERCIAL_LICENSE_VERIFIED','PERSONAL_PRIVATE_USE','PRIVATE_PROCESSING_ONLY',
    'RIGHTS_UNKNOWN','RIGHTS_REJECTED','TAKEDOWN_PENDING','REMOVED')),
  rights_expires_at timestamptz NULL,
  legal_signoff_ref text NULL,                                  -- required for OFFICIAL_PERMISSION_VERIFIED based on a site policy
  approved_by uuid NULL FK identity.users, approved_at timestamptz NULL,
  owner_user_id uuid NULL FK identity.users,                    -- STUDENT_UPLOAD sources
  CHECK (rights_status NOT IN ('PUBLIC_DOMAIN_VERIFIED','OPEN_LICENSE_VERIFIED','OFFICIAL_PERMISSION_VERIFIED','COMMERCIAL_LICENSE_VERIFIED')
         OR (approved_by IS NOT NULL AND (permission_document_key IS NOT NULL OR licence_url IS NOT NULL))),
  CHECK (source_kind <> 'STUDENT_UPLOAD' OR rights_status = 'PERSONAL_PRIVATE_USE'),
  [audit cols] [soft] [ver]
)
INDEX (rights_status); INDEX (rights_expires_at) WHERE rights_expires_at IS NOT NULL

content_licenses (id uuid PK, source_id uuid NOT NULL FK question_sources, licence_name text NOT NULL, licence_url text NULL,
  scope_description text NOT NULL, territory text[] NOT NULL, starts_at timestamptz NOT NULL, expires_at timestamptz NULL,
  agreement_document_key text NOT NULL, fee_amount numeric(12,4) NULL, fee_currency char(3) NULL, [audit cols] [ver])

content_permissions (                                           -- explicit grants, e.g. email from the organising institute
  id uuid PK, source_id uuid NOT NULL FK question_sources,
  granted_by_party text NOT NULL, grant_reference text NOT NULL, evidence_document_key text NOT NULL,
  permits text[] NOT NULL,                                      -- 'PUBLIC_DISPLAY','COMMERCIAL','REDISTRIBUTION','AI_PROCESSING','DERIVATIVES'
  conditions text NULL, starts_at timestamptz NOT NULL, expires_at timestamptz NULL,
  revoked_at timestamptz NULL, [audit cols]
)
INDEX (source_id)

content_attributions (id uuid PK, source_id uuid NOT NULL FK question_sources, language text NOT NULL,
  template_text text NOT NULL, placement text NOT NULL CHECK (placement IN ('QUESTION_FOOTER','PAPER_HEADER','SOLUTION_FOOTER','ASSET_CAPTION')),
  UNIQUE (source_id, language, placement))

book_licenses (id uuid PK, source_id uuid NOT NULL FK question_sources, title text NOT NULL, author text NOT NULL,
  publisher text NOT NULL, edition text NULL, isbn text NULL, licence_owner text NOT NULL, scope text NOT NULL,
  permission_status text NOT NULL CHECK (permission_status IN ('REQUESTED','GRANTED','DENIED','EXPIRED','REVOKED')),
  expires_at timestamptz NULL, allowed_display_rights text[] NOT NULL, [audit cols] [ver])

copyright_complaints (
  id uuid PK, complainant_name text NOT NULL, complainant_email citext NOT NULL, complainant_org text NULL,
  claimed_work_description text NOT NULL, infringing_urls text[] NOT NULL, statement_of_good_faith boolean NOT NULL,
  evidence_keys text[] NOT NULL DEFAULT '{}',
  status text NOT NULL CHECK (status IN ('RECEIVED','UNDER_REVIEW','ACTIONED','REJECTED','WITHDRAWN')),
  received_at timestamptz NOT NULL DEFAULT now(), acknowledged_at timestamptz NULL, due_at timestamptz NOT NULL,
  [ver]
)
INDEX (status, due_at)

takedown_requests (
  id uuid PK, complaint_id uuid NULL FK copyright_complaints, source_id uuid NULL FK question_sources,
  question_ids uuid[] NOT NULL DEFAULT '{}', scope text NOT NULL CHECK (scope IN ('SOURCE','QUESTIONS','ASSETS')),
  status text NOT NULL CHECK (status IN ('OPEN','CONTENT_HIDDEN','REMOVED','RESTORED','REJECTED')),
  hidden_at timestamptz NULL, decided_at timestamptz NULL, decided_by uuid NULL FK identity.users,
  decision_notes text NULL, due_at timestamptz NOT NULL, [audit cols] [ver]
)
INDEX (status, due_at); INDEX (source_id)

content_review_history (id uuid PK, entity_type text NOT NULL, entity_id uuid NOT NULL,
  action text NOT NULL, from_status text NULL, to_status text NULL, reason text NULL,
  actor_user_id uuid NOT NULL FK identity.users, created_at timestamptz NOT NULL DEFAULT now())
INDEX (entity_type, entity_id, created_at DESC)
```

## 6. Documents (`documents`)

```mermaid
erDiagram
  users ||--o{ document_uploads : uploads
  question_sources |o--o{ document_uploads : "source of"
  question_papers |o--o{ document_uploads : "paper of"
  document_uploads ||--o{ document_pages : has
  document_uploads ||--o{ document_extraction_jobs : "processed by"
  document_extraction_jobs ||--o{ document_extracted_questions : yields
  document_extracted_questions |o--o| questions : "promoted to"
  document_extracted_questions ||--o{ document_question_matches : "matched as"
  questions ||--o{ document_question_matches : "matched PYQ"
```

```sql
document_uploads (
  id uuid PK, uploaded_by uuid NOT NULL FK identity.users,
  processing_mode text NOT NULL CHECK (processing_mode IN ('A_PRIVATE_PERSONAL','A_ADMIN_PRIVATE','B_ADMIN_IMPORT','C_OPEN_LICENCE','D_LICENSED_COMMERCIAL')),
  source_id uuid NOT NULL FK rights.question_sources,
  original_filename text NOT NULL, declared_mime text NOT NULL, detected_mime text NULL,
  size_bytes bigint NOT NULL CHECK (size_bytes > 0),
  sha256 bytea NULL, object_key text NULL,                     -- set after storage; prefix encodes mode: originals/private/{user_id}/..., originals/admin/...
  page_count int NULL, language_hint text NULL,
  exam_id uuid NULL FK catalogue.exams, paper_id uuid NULL FK catalogue.question_papers,
  document_role text NOT NULL CHECK (document_role IN ('QUESTION_PAPER','ANSWER_KEY','SOLUTIONS','STUDY_MATERIAL','BOOK_EXCERPT')),
  status text NOT NULL,                                        -- mirrors latest job state for listing
  malware_scan_result text NULL CHECK (malware_scan_result IN ('CLEAN','INFECTED','ERROR')),
  duplicate_of_id uuid NULL FK document_uploads,
  [audit cols] [soft] [ver]
)
UNIQUE (sha256, uploaded_by) WHERE deleted_at IS NULL   -- per-user dedupe; admin-wide dedupe flagged, not blocked
INDEX (uploaded_by, created_at DESC); INDEX (status); INDEX (paper_id)

document_pages (id uuid PK, document_id uuid NOT NULL FK document_uploads ON DELETE CASCADE, page_no int NOT NULL,
  width_pt numeric(8,2) NOT NULL, height_pt numeric(8,2) NOT NULL, image_object_key text NULL, image_dpi smallint NULL,
  text_layer_quality text NOT NULL CHECK (text_layer_quality IN ('GOOD','POOR','NONE')),
  extracted_text text NULL, text_blocks jsonb NULL,             -- [{bbox, text, font, source:'TEXT_LAYER'|'OCR', confidence}]
  ocr_engine text NULL, ocr_confidence numeric(4,3) NULL, layout_regions jsonb NULL,
  UNIQUE (document_id, page_no))

document_extraction_jobs (
  id uuid PK, document_id uuid NOT NULL FK document_uploads,
  state text NOT NULL,                                          -- state machine in DOCUMENT_PIPELINE §3
  current_stage text NOT NULL, stage_attempts smallint NOT NULL DEFAULT 0,
  stage_checkpoint jsonb NULL,                                  -- resumable state per stage
  last_error_code text NULL, last_error_detail text NULL,       -- no document content in errors
  progress_pct smallint NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
  pipeline_version text NOT NULL, started_at timestamptz NULL, finished_at timestamptz NULL,
  [audit cols] [ver]
)
INDEX (state); INDEX (document_id)

document_extracted_questions (
  id uuid PK, document_id uuid NOT NULL FK document_uploads, job_id uuid NOT NULL FK document_extraction_jobs,
  sequence_no int NOT NULL, printed_number text NULL, detected_type text NULL,
  raw_extraction jsonb NOT NULL, normalised jsonb NULL,         -- stem, options, answer, explanation, passage ref
  page_ids uuid[] NOT NULL, bounding_boxes jsonb NOT NULL,
  confidence numeric(4,3) NOT NULL, low_confidence_reasons text[] NOT NULL DEFAULT '{}',
  aligned_key jsonb NULL, key_alignment_status text NULL CHECK (key_alignment_status IN ('MATCHED','MISSING','CONFLICT','NOT_APPLICABLE')),
  review_status text NOT NULL CHECK (review_status IN ('PENDING','APPROVED','EDITED_APPROVED','REJECTED')),
  question_id uuid NULL FK questions.questions,                 -- set when promoted
  [ver], UNIQUE (job_id, sequence_no)
)
INDEX (document_id, review_status)

document_question_matches (
  id uuid PK, extracted_question_id uuid NOT NULL FK document_extracted_questions,
  matched_question_id uuid NULL FK questions.questions,
  category text NOT NULL CHECK (category IN ('EXACT','NEAR','CONCEPT','RELATED','NO_MATCH')),
  score numeric(5,4) NULL, matching_concepts text[] NOT NULL DEFAULT '{}',
  detection_method text NOT NULL, model_version text NULL,
  verification_status text NOT NULL CHECK (verification_status IN ('UNVERIFIED','CONFIRMED','REJECTED','RECATEGORISED')),
  verified_by uuid NULL, verified_at timestamptz NULL, created_at timestamptz NOT NULL DEFAULT now()
)
INDEX (extracted_question_id); INDEX (matched_question_id)
```

## 7. AI (`ai`)

```mermaid
erDiagram
  ai_providers ||--o{ ai_provider_models : offers
  ai_provider_models ||--o{ ai_task_configs : "routed to"
  ai_budgets }o--o| ai_providers : "scope PROVIDER (by code)"
  ai_task_configs ||--o{ ai_usage_logs : "metered as (by task)"
  ai_usage_logs }o--o| ai_response_cache : "cache hit"
  questions ||--o{ ai_classifications : "classified by"
  question_versions ||--o{ ai_classifications : "version classified"
  ai_classifications |o--o{ question_topics : "suggests"
  users ||--o{ ai_generation_jobs : requests
```

```sql
ai_providers (id uuid PK, code text UNIQUE NOT NULL CHECK (code IN ('OPENAI','GEMINI','OLLAMA')), display_name text NOT NULL,
  enabled boolean NOT NULL DEFAULT false, production_allowed boolean NOT NULL DEFAULT false,
  legal_review_ref text NULL, policy_version_reviewed text NULL, policy_reviewed_at date NULL,
  zero_data_retention_confirmed boolean NOT NULL DEFAULT false, health_status text NOT NULL DEFAULT 'UNKNOWN',
  [audit cols] [ver])
CHECK (code <> 'GEMINI' OR NOT production_allowed OR legal_review_ref IS NOT NULL)

ai_provider_models (id uuid PK, provider_id uuid NOT NULL FK ai_providers, model_id text NOT NULL,   -- ids only here, never in code
  capabilities text[] NOT NULL,                                 -- 'TEXT','STRUCTURED','IMAGE','EMBED'
  input_price_per_mtok numeric(12,6) NULL, output_price_per_mtok numeric(12,6) NULL, price_currency char(3) NOT NULL DEFAULT 'USD',
  context_window int NULL, enabled boolean NOT NULL DEFAULT true, licence_note text NULL,          -- Ollama model licence
  [audit cols] [ver], UNIQUE (provider_id, model_id))

ai_task_configs (id uuid PK, task text NOT NULL UNIQUE CHECK (task IN ('CLASSIFICATION','SUBJECT_CHAPTER_MAPPING','TOPIC_SUBTOPIC_MAPPING',
    'EXPLANATION','ANSWER_VERIFICATION','IMAGE_QUESTION_UNDERSTANDING','DUPLICATE_ASSIST','PRACTICE_GENERATION','DIFFICULTY_ESTIMATION','WEAK_TOPIC_PHRASING')),
  primary_model_id uuid NOT NULL FK ai_provider_models, fallback_model_ids uuid[] NOT NULL DEFAULT '{}',
  max_output_tokens int NOT NULL, temperature numeric(3,2) NULL, timeout_seconds int NOT NULL,
  max_retries smallint NOT NULL, prompt_version text NOT NULL, confidence_threshold numeric(4,3) NULL,
  enabled boolean NOT NULL DEFAULT true, [audit cols] [ver])

ai_budgets (id uuid PK, scope text NOT NULL CHECK (scope IN ('GLOBAL','PROVIDER','TASK')), scope_ref text NULL,
  period text NOT NULL CHECK (period IN ('DAY','MONTH')), limit_amount numeric(12,4) NOT NULL, currency char(3) NOT NULL,
  alert_thresholds numeric(3,2)[] NOT NULL DEFAULT '{0.5,0.8,1.0}', [audit cols] [ver], UNIQUE (scope, scope_ref, period))

ai_usage_logs (id uuid PK, request_id text NOT NULL, task text NOT NULL, provider_code text NOT NULL, model_id text NOT NULL,
  prompt_version text NOT NULL, input_hash bytea NOT NULL, input_tokens int NULL, output_tokens int NULL,
  cost_amount numeric(12,6) NULL, cost_currency char(3) NULL, latency_ms int NOT NULL, cache_hit boolean NOT NULL,
  outcome text NOT NULL CHECK (outcome IN ('OK','SCHEMA_INVALID','REFUSAL','TIMEOUT','PROVIDER_ERROR','BUDGET_BLOCKED','CIRCUIT_OPEN')),
  subject_type text NULL, subject_id uuid NULL,                 -- question/document/mock the cost is attributed to; never a user id
  created_at timestamptz NOT NULL DEFAULT now())
INDEX (created_at); INDEX (task, created_at); INDEX (subject_type, subject_id)

ai_response_cache (cache_key bytea PK,                          -- SHA-256(task, provider, model, prompt_version, input_hash)
  task text NOT NULL, response jsonb NOT NULL, schema_version smallint NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NULL, hit_count int NOT NULL DEFAULT 0)
INDEX (expires_at)

ai_classifications (id uuid PK, question_id uuid NOT NULL FK questions.questions, question_version_id uuid NOT NULL FK questions.question_versions,
  method text NOT NULL CHECK (method IN ('RULES','EMBEDDING_KNN','LLM','HUMAN')),
  provider_code text NULL, model_id text NULL, prompt_version text NULL, input_hash bytea NOT NULL,
  result jsonb NOT NULL,                                        -- {topics:[{node_type,node_id,weight}], difficulty, format, concepts[], tags[], prerequisites[], suggestions[]}
  confidence numeric(4,3) NOT NULL, disagreement boolean NOT NULL DEFAULT false,
  status text NOT NULL CHECK (status IN ('PROPOSED','QUEUED_FOR_REVIEW','APPROVED','CORRECTED','REJECTED')),
  reviewed_by uuid NULL, reviewed_at timestamptz NULL, created_at timestamptz NOT NULL DEFAULT now())
INDEX (question_id, created_at DESC); INDEX (status)

ai_generation_jobs (id uuid PK, requested_by uuid NULL FK identity.users, exam_id uuid NOT NULL, target jsonb NOT NULL,  -- topic, difficulty, type, count
  status text NOT NULL, model_id text NULL, prompt_version text NULL, created_count int NOT NULL DEFAULT 0, blocked_count int NOT NULL DEFAULT 0,
  [audit cols] [ver])

ai_processing_jobs (id uuid PK, task text NOT NULL, subject_type text NOT NULL, subject_id uuid NOT NULL,
  status text NOT NULL CHECK (status IN ('QUEUED','RUNNING','SUCCEEDED','FAILED','DEFERRED_BUDGET','DEAD_LETTER')),
  attempts smallint NOT NULL DEFAULT 0, last_error_code text NULL, celery_task_id text NULL,
  [audit cols], UNIQUE (task, subject_type, subject_id, status) WHERE status IN ('QUEUED','RUNNING'))   -- idempotency
```

## 8. Similarity, solutions, review (`similarity`, `solutions`, `review`)

```mermaid
erDiagram
  question_versions ||--o| question_embeddings : "embedded as"
  question_versions ||--o| question_minhash : "signature"
  questions ||--o{ question_similarities : "question_a / question_b"
  questions ||--o{ question_explanations : "explained by"
  question_explanations ||--o{ question_solution_versions : versions
  question_sources |o--o{ question_explanations : "source of"
  question_papers ||--o{ answer_key_versions : "keyed by"
  question_sources |o--o{ answer_key_versions : "official key source"
  review_queue }o--|| reviewable_item : "item_type + item_id (polymorphic)"
```

```sql
question_embeddings (question_version_id uuid PK FK questions.question_versions, model_key text NOT NULL,  -- e.g. 'bge-m3@<revision>'
  embedding halfvec(1024) NOT NULL, text_hash bytea NOT NULL, created_at timestamptz NOT NULL DEFAULT now())
INDEX USING hnsw (embedding halfvec_cosine_ops) WITH (m = 16, ef_construction = 64)

question_minhash (question_version_id uuid PK, signature int[] NOT NULL, band_keys bytea[] NOT NULL)
INDEX USING gin (band_keys)                                     -- LSH bands for near-duplicate candidates

question_similarities (id uuid PK, question_a_id uuid NOT NULL FK questions.questions, question_b_id uuid NOT NULL FK questions.questions,
  CHECK (question_a_id < question_b_id),                        -- one row per unordered pair
  category text NOT NULL CHECK (category IN ('EXACT','NEAR','CONCEPT','NO_MATCH')),  -- RELATED is document-matching only (spec E5)
  score numeric(5,4) NOT NULL, shared_concepts text[] NOT NULL DEFAULT '{}',
  detection_method text NOT NULL CHECK (detection_method IN ('HASH','MINHASH','STRUCTURAL','EMBEDDING','CONCEPT_TAGS','PHASH','LLM_ASSIST','HUMAN')),
  model_version text NULL,
  verification_status text NOT NULL DEFAULT 'UNVERIFIED' CHECK (verification_status IN ('UNVERIFIED','CONFIRMED','REJECTED','RECATEGORISED')),
  verified_by uuid NULL, verified_at timestamptz NULL, [ver],
  UNIQUE (question_a_id, question_b_id))
INDEX (category) WHERE verification_status = 'CONFIRMED'; INDEX (question_b_id)

question_explanations (                                         -- one row per solution
  id uuid PK, question_id uuid NOT NULL FK questions.questions, applies_to_version_id uuid NOT NULL FK questions.question_versions,
  category text NOT NULL CHECK (category IN ('OFFICIAL','LICENSED','EXPERT_VERIFIED','AI_GENERATED')),
  language text NOT NULL, current_version_id uuid NULL,
  source_id uuid NULL FK rights.question_sources, licence_note text NULL,
  provider_code text NULL, model_id text NULL, generated_at timestamptz NULL,
  CHECK ((category = 'AI_GENERATED') = (model_id IS NOT NULL)),
  verification_status text NOT NULL CHECK (verification_status IN ('UNVERIFIED','CHECKER_PASSED','CHECKER_FAILED','KEY_CONFLICT','EXPERT_VERIFIED','REJECTED')),
  reviewer_id uuid NULL FK identity.users, reviewed_at timestamptz NULL,
  publication_status text NOT NULL DEFAULT 'DRAFT' CHECK (publication_status IN ('DRAFT','PUBLISHED','WITHDRAWN')),
  CHECK (publication_status <> 'PUBLISHED' OR verification_status IN ('EXPERT_VERIFIED') OR category IN ('OFFICIAL','LICENSED')),
  [demo] [audit cols] [soft] [ver]
)
INDEX (question_id, category)

question_solution_versions (id uuid PK, explanation_id uuid NOT NULL FK question_explanations, version_no int NOT NULL,
  body_markdown text NOT NULL, steps jsonb NOT NULL, final_answer jsonb NULL, derivation_md text NULL,
  formulas_used text[] NOT NULL DEFAULT '{}', wrong_option_notes jsonb NULL, related_concepts text[] NOT NULL DEFAULT '{}',
  checker_result jsonb NULL,                                    -- deterministic checker output
  created_at timestamptz NOT NULL DEFAULT now(), created_by uuid NULL, UNIQUE (explanation_id, version_no))

answer_key_versions (id uuid PK, paper_id uuid NOT NULL FK catalogue.question_papers,
  key_kind text NOT NULL CHECK (key_kind IN ('PROVISIONAL','FINAL')), source_id uuid NOT NULL FK rights.question_sources,
  published_on date NULL, document_id uuid NULL FK documents.document_uploads,
  dropped_question_numbers text[] NOT NULL DEFAULT '{}', bonus_question_numbers text[] NOT NULL DEFAULT '{}',
  [audit cols], UNIQUE (paper_id, key_kind))

review_queue (id uuid PK, item_type text NOT NULL CHECK (item_type IN ('EXTRACTED_QUESTION','CLASSIFICATION','SIMILARITY_LINK','DOCUMENT_MATCH',
    'AI_SOLUTION','KEY_CONFLICT','CHECKER_MISMATCH','GENERATED_QUESTION','RIGHTS_APPROVAL','PUBLICATION')),
  item_id uuid NOT NULL, reason text NOT NULL, priority smallint NOT NULL DEFAULT 3,
  exam_id uuid NULL, status text NOT NULL CHECK (status IN ('OPEN','CLAIMED','RESOLVED','DISMISSED')),
  claimed_by uuid NULL, claimed_until timestamptz NULL, resolved_by uuid NULL, resolution text NULL,
  created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz NULL, [ver],
  UNIQUE (item_type, item_id) WHERE status IN ('OPEN','CLAIMED'))
INDEX (status, item_type, priority, created_at)
```

## 9. Mocks and attempts (`mocks`, `attempts`)

```mermaid
erDiagram
  mock_tests ||--o{ mock_sections : has
  mock_sections ||--o{ mock_questions : contains
  mock_tests ||--o{ test_attempts : "attempted as"
  test_attempts ||--o{ student_responses : records
  test_attempts ||--o{ attempt_events : logs
  test_attempts ||--o| attempt_results : "scored as"
```

```sql
mock_tests (
  id uuid PK, exam_id uuid NOT NULL FK catalogue.exams, owner_user_id uuid NULL FK identity.users,  -- NULL = platform mock
  title text NOT NULL, mode text NOT NULL CHECK (mode IN ('FULL_LENGTH','YEAR_PAPER','SUBJECT','CHAPTER','TOPIC','EXACT_REPEAT','NEAR_REPEAT',
    'CONCEPT_REPEAT','BOOK','AI_PRACTICE','WEAK_TOPIC','CUSTOM','DOCUMENT')),
  sharing text NOT NULL CHECK (sharing IN ('PRIVATE','PUBLIC')),
  settings jsonb NOT NULL,                                      -- builder inputs (years, topics, mixes, sources, strategy, shuffle flags)
  marking_scheme jsonb NOT NULL,                                -- copy at creation; separate from official scheme
  duration_seconds int NOT NULL CHECK (duration_seconds > 0),
  reveal_policy text NOT NULL CHECK (reveal_policy IN ('AFTER_SUBMIT','AFTER_EACH_QUESTION_PRACTICE')),
  disconnect_grace_seconds int NOT NULL DEFAULT 120,
  contains_private_content boolean NOT NULL,
  CHECK (NOT (sharing = 'PUBLIC' AND contains_private_content)),
  status text NOT NULL CHECK (status IN ('DRAFT','READY','ARCHIVED')),
  [demo] [audit cols] [soft] [ver]
)
INDEX (owner_user_id, created_at DESC); INDEX (exam_id, sharing, status)

mock_sections (id uuid PK, mock_id uuid NOT NULL FK mock_tests ON DELETE CASCADE, title text NOT NULL, sort_order int NOT NULL,
  time_limit_seconds int NULL, UNIQUE (mock_id, sort_order))

mock_questions (                                                -- snapshot: pins immutable versions
  id uuid PK, mock_id uuid NOT NULL FK mock_tests ON DELETE CASCADE, section_id uuid NOT NULL FK mock_sections,
  question_id uuid NOT NULL FK questions.questions, question_version_id uuid NOT NULL FK questions.question_versions,
  position int NOT NULL, marks_correct numeric(5,2) NOT NULL, marks_wrong numeric(5,2) NOT NULL, partial_rule jsonb NULL,
  origin_label text NOT NULL,                                   -- shown in UI: OFFICIAL_PYQ/LICENSED/EXPERT_VERIFIED/AI_GENERATED/PRIVATE_UPLOAD
  option_order uuid[] NULL,                                     -- only if shuffle allowed
  UNIQUE (mock_id, position), UNIQUE (mock_id, question_id))

test_attempts (
  id uuid PK, mock_id uuid NOT NULL FK mock_tests, user_id uuid NOT NULL FK identity.users,
  status text NOT NULL CHECK (status IN ('IN_PROGRESS','SUBMITTED','AUTO_SUBMITTED','ABANDONED_SCORED','VOIDED')),
  started_at timestamptz NOT NULL, deadline_at timestamptz NOT NULL, submitted_at timestamptz NULL,
  submit_idempotency_key text NULL,
  active_device_id uuid NULL, write_token_hash bytea NOT NULL, write_token_rotated_at timestamptz NOT NULL,
  extra_time_seconds int NOT NULL DEFAULT 0,                    -- accommodation where exam rules allow
  version int NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (deadline_at > started_at)
)
UNIQUE (mock_id, user_id) WHERE status = 'IN_PROGRESS'          -- one live attempt per mock per user
INDEX (user_id, started_at DESC); INDEX (status, deadline_at) WHERE status = 'IN_PROGRESS'

student_responses (
  attempt_id uuid NOT NULL FK test_attempts, question_id uuid NOT NULL FK questions.questions,
  PRIMARY KEY (attempt_id, question_id),                        -- spec K1 unique key
  response_payload jsonb NULL, payload_schema_version smallint NOT NULL,
  palette_state text NOT NULL CHECK (palette_state IN ('NOT_VISITED','NOT_ANSWERED','ANSWERED','MARKED','ANSWERED_MARKED')),
  seq int NOT NULL CHECK (seq >= 0),                            -- monotonically increasing per (attempt, question); stale writes rejected
  client_ts timestamptz NOT NULL, server_received_at timestamptz NOT NULL DEFAULT now(),
  time_spent_ms int NOT NULL DEFAULT 0, device_id uuid NULL,
  version int NOT NULL DEFAULT 1                                 -- spec K1 version column
)

attempt_events (id uuid PK, attempt_id uuid NOT NULL FK test_attempts, event_type text NOT NULL CHECK (event_type IN
  ('STARTED','RESUMED','TAKEOVER','STALE_WRITE_REJECTED','LATE_WRITE_REJECTED','OFFLINE_SYNC','SUBMITTED','AUTO_SUBMITTED','FULLSCREEN_EXIT','SECTION_CHANGED')),
  payload jsonb NULL, device_id uuid NULL, created_at timestamptz NOT NULL DEFAULT now())
INDEX (attempt_id, created_at)

idempotency_keys (key text NOT NULL, user_id uuid NOT NULL, endpoint text NOT NULL,
  request_hash bytea NOT NULL, response_status smallint NULL, response_body jsonb NULL,
  created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
  PRIMARY KEY (user_id, endpoint, key))
INDEX (expires_at)

attempt_results (attempt_id uuid PK FK test_attempts, scoring_version text NOT NULL,
  total_marks numeric(7,2) NOT NULL, max_marks numeric(7,2) NOT NULL, correct int NOT NULL, incorrect int NOT NULL,
  unattempted int NOT NULL, partial int NOT NULL, negative_marks numeric(7,2) NOT NULL, accuracy numeric(5,4) NULL,
  time_spent_ms bigint NOT NULL, breakdown jsonb NOT NULL,      -- per section/subject/chapter/topic; per-question marks
  percentile numeric(5,2) NULL, comparison_group_size int NULL,
  CHECK ((percentile IS NULL) = (comparison_group_size IS NULL)),
  computed_at timestamptz NOT NULL DEFAULT now())
```

Atomic submission: `UPDATE test_attempts SET status='SUBMITTED', submitted_at=now(), submit_idempotency_key=$k, version=version+1
WHERE id=$1 AND status='IN_PROGRESS' RETURNING *`; then scoring and the `attempt_results` insert in the same transaction.
A retry with the same key finds `status='SUBMITTED'` and returns the stored result.

Autosave: `INSERT ... ON CONFLICT (attempt_id, question_id) DO UPDATE SET ... , version = student_responses.version + 1
WHERE EXCLUDED.seq > student_responses.seq` — zero rows updated means a stale write (409 with current state).
The write is only accepted when the attempt is `IN_PROGRESS`, the write token matches, and
`now() <= deadline_at + extra_time + grace` with `client_ts <= deadline_at + extra_time` (G1 disconnection policy).

## 10. Student workspace, analytics and platform

```mermaid
erDiagram
  users ||--o{ student_bookmarks : bookmarks
  questions ||--o{ student_bookmarks : "bookmarked"
  users ||--o{ student_notes : writes
  users ||--o{ student_progress : "progress per syllabus node"
  users ||--o{ offline_packs : downloads
  exams ||--o{ analytics_snapshots : "precomputed for"
  users ||--o{ notifications : receives
  users |o--o{ audit_logs : "actor (nullable for system)"
  outbox_events }o--|| aggregate : "aggregate_type + aggregate_id"
```

```sql
student_bookmarks (user_id uuid NOT NULL FK identity.users, question_id uuid NOT NULL FK questions.questions,
  created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (user_id, question_id))
student_notes (id uuid PK, user_id uuid NOT NULL, question_id uuid NULL, chapter_id uuid NULL, body_markdown text NOT NULL
  CHECK (char_length(body_markdown) <= 20000), [audit cols] [soft] [ver])
INDEX (user_id, updated_at DESC)
student_progress (user_id uuid NOT NULL, node_type text NOT NULL, node_id uuid NOT NULL, attempted int NOT NULL, correct int NOT NULL,
  time_spent_ms bigint NOT NULL, last_activity_at timestamptz NOT NULL, PRIMARY KEY (user_id, node_type, node_id))
offline_packs (id uuid PK, user_id uuid NOT NULL, exam_id uuid NOT NULL, title text NOT NULL, question_version_ids uuid[] NOT NULL,
  includes_answers boolean NOT NULL, content_hash bytea NOT NULL, rights_checked_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
  [audit cols])
INDEX (user_id)

analytics_snapshots (id uuid PK, exam_id uuid NOT NULL, kind text NOT NULL, filters_hash bytea NOT NULL, filters jsonb NOT NULL,
  payload jsonb NOT NULL,
  completeness jsonb NOT NULL,                                  -- {papers_available, years_covered:[..], questions_classified, completeness_pct, last_updated, insufficient:boolean}
  computed_at timestamptz NOT NULL, source_watermark timestamptz NOT NULL, UNIQUE (exam_id, kind, filters_hash))

audit_logs (                                                    -- append-only (§11)
  id uuid PK, seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE,   -- chain order (UUIDv7 can tie across processes)
  occurred_at timestamptz NOT NULL DEFAULT now(), actor_user_id uuid NULL, actor_role text NULL,
  action text NOT NULL, entity_type text NOT NULL, entity_id uuid NULL, request_id text NULL,
  before jsonb NULL, after jsonb NULL,                          -- redacted diffs: no secrets, no document text, no passwords
  ip_hash bytea NULL, prev_hash bytea NULL, row_hash bytea NOT NULL   -- hash chain for tamper evidence
)
INDEX (entity_type, entity_id, occurred_at DESC); INDEX (actor_user_id, occurred_at DESC); INDEX (occurred_at)

feature_flags (key text PK, enabled boolean NOT NULL, rules jsonb NULL, description text NOT NULL, [audit cols] [ver])
system_settings (key text PK, value jsonb NOT NULL, schema_version smallint NOT NULL, description text NOT NULL, [audit cols] [ver])
notifications (id uuid PK, user_id uuid NOT NULL, channel text NOT NULL CHECK (channel IN ('EMAIL','IN_APP','PUSH')),
  template_key text NOT NULL, payload jsonb NOT NULL, status text NOT NULL CHECK (status IN ('QUEUED','SENT','FAILED','READ')),
  sent_at timestamptz NULL, read_at timestamptz NULL, created_at timestamptz NOT NULL DEFAULT now())
INDEX (user_id, created_at DESC) ; INDEX (status) WHERE status = 'QUEUED'
outbox_events (id uuid PK, event_type text NOT NULL, aggregate_type text NOT NULL, aggregate_id uuid NOT NULL, payload jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(), published_at timestamptz NULL, attempts smallint NOT NULL DEFAULT 0)
INDEX (created_at) WHERE published_at IS NULL
```

### `platform.idempotency_keys` (migration 0002, M1)

```sql
idempotency_keys (
  scope text NOT NULL,                       -- 'user:<uuid>'
  route text NOT NULL,                       -- 'POST /api/v1/users/me/privacy-requests' (route template)
  key text NOT NULL CHECK (key ~ '^[A-Za-z0-9_-]{16,64}$'),
  request_hash bytea NOT NULL,               -- SHA-256 of the canonical JSON body
  status_code smallint NOT NULL CHECK (status_code BETWEEN 200 AND 299),
  response_body jsonb NOT NULL,              -- exactly what the caller already received
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,           -- created_at + 48 h
  PRIMARY KEY (scope, route, key)
)
INDEX (expires_at)
```

Written in the same transaction as the write it describes. Same-key requests are serialised with a
transaction-scoped advisory lock. Expired rows are ignored and replaced on reuse; a periodic purge job arrives with the
workers (M3). Grants: `app_rw` and `app_exam` SELECT, INSERT, DELETE.

## 11. Database-level enforcement

### Rights (spec F2: "service layer and database policy")

```sql
CREATE FUNCTION rights.source_allows_public(src uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = rights, pg_temp AS $$
  SELECT EXISTS (
    SELECT 1 FROM rights.question_sources s
    WHERE s.id = src AND s.deleted_at IS NULL
      AND s.rights_status IN ('PUBLIC_DOMAIN_VERIFIED','OPEN_LICENSE_VERIFIED','OFFICIAL_PERMISSION_VERIFIED','COMMERCIAL_LICENSE_VERIFIED')
      AND s.allows_public_display AND 'IN' = ANY (s.geographic_scope)
      AND s.approved_by IS NOT NULL
      AND (s.rights_expires_at IS NULL OR s.rights_expires_at > now()));
$$;

CREATE FUNCTION questions.question_is_public(q questions.questions) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT q.deleted_at IS NULL AND q.visibility_scope = 'BANK' AND q.publication_status = 'PUBLISHED'
     AND q.published_version_id IS NOT NULL
     AND EXISTS (SELECT 1 FROM questions.question_source_links l WHERE l.question_id = q.id)
     AND NOT EXISTS (SELECT 1 FROM questions.question_source_links l
                     WHERE l.question_id = q.id AND NOT rights.source_allows_public(l.source_id));
$$;

-- Delivery-time re-check used by the exam pool (app_exam has EXECUTE on this function only).
CREATE FUNCTION rights.question_is_displayable(qv uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = questions, rights, pg_temp AS $$
  SELECT EXISTS (
    SELECT 1 FROM questions.question_versions v JOIN questions.questions q ON q.id = v.question_id
    WHERE v.id = qv AND q.deleted_at IS NULL
      AND NOT EXISTS (SELECT 1 FROM questions.question_source_links l
                      WHERE l.question_id = q.id AND NOT rights.source_allows_public(l.source_id))
      AND EXISTS (SELECT 1 FROM questions.question_source_links l WHERE l.question_id = q.id));
$$;
-- Owner-private items (origin PRIVATE_UPLOAD) are checked by owner id in the attempts service instead.
REVOKE ALL ON FUNCTION rights.question_is_displayable(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION rights.question_is_displayable(uuid) TO app_exam, app_rw;

ALTER TABLE questions.questions ENABLE ROW LEVEL SECURITY;
CREATE POLICY public_read ON questions.questions FOR SELECT TO app_public_ro USING (questions.question_is_public(questions));
-- Equivalent policies on question_versions, question_options, question_languages, question_assets, question_passages,
-- question_explanations (+ explanation-specific source check), joined through the parent question.
CREATE VIEW questions.v_public_questions WITH (security_barrier) AS SELECT ... WHERE questions.question_is_public(q);
```

`app_rw` does not bypass RLS for public endpoints because public endpoints use a separate connection pool that logs
in as `app_public_ro`. Rule: **every public read path uses the public pool** (enforced by a FastAPI dependency
`PublicDB` and a test that enumerates public routes).

#### As built in migration 0003 (M2)

The predicate above is unchanged; its packaging differs where PostgreSQL required it:

- **No whole-row function in a policy.** The `questions.questions` policy writes the predicate inline and calls
  `questions.question_rights_allow_public(id)` for the source check. Child tables use `SECURITY DEFINER` helpers
  that take an id: `question_id_is_public`, `version_is_public` (true only for the question's *published* version,
  so draft revisions stay hidden), and `passage_is_public`. The helpers run as the owner, which bypasses RLS, so the
  policies cannot recurse.
- **RLS is default-deny for every role without a policy,** so `app_rw` gets an explicit `rw_all` policy on each
  RLS table. Staff screens therefore still see drafts and blocked rows.
- **`app_public_ro` cannot read `rights.question_sources` at all.** It reads `rights.v_public_sources` instead:
  name, kind, attribution and licence of cleared sources only, with no contact details and no evidence keys.
  Public answers also require `is_authoritative` and a cleared answer source.
- **EXECUTE on functions in `rights` and `questions` is revoked from PUBLIC.** `app_public_ro` has EXECUTE only on
  the five helpers its policies call. `rights.question_is_displayable` goes to `app_rw` now; `app_exam` gets it with
  the rest of its grants in M6.
- **Catalogue tables** (`exam_categories`, `exams`, `question_papers`) hide soft-deleted rows from the public role.
  Syllabus tables have no RLS, because they hold no rights-bearing content.
- **Invariants in the database.**
  - Locked versions reject UPDATE and DELETE, and their options, answers and languages reject any change.
  - A trigger keeps demo questions and real sources apart.
  - CHECK constraints enforce three rules:
    - Verified rights need an approver plus evidence (a permission key or licence URL).
    - `STUDENT_UPLOAD` sources are `PERSONAL_PRIVATE_USE` only, and `PRIVATE_UPLOAD` questions are `OWNER_PRIVATE`.
    - `PUBLISHED` requires `BANK`, a published version, a `published_at` and `VERIFIED`.
- **Login role.** `examverse_public` (in `app_public_ro`) joins `examverse_app` and `examverse_exam`, in the Compose
  init script, the migrate job's grants and the test cluster.
- **Tests:** `tests/integration/test_catalogue_rights_db.py`. It reads 11 rights cases through the real public role,
  covers takedown without republishing, staff-only functions, immutability and the CHECKs. Mutation-checked:
  dropping the India scope or opening `question_versions` fails the suite.

### Audit log immutability

```sql
REVOKE UPDATE, DELETE, TRUNCATE ON platform.audit_logs FROM PUBLIC, app_rw, app_exam;
CREATE TRIGGER audit_logs_no_mutation BEFORE UPDATE OR DELETE ON platform.audit_logs
  FOR EACH ROW EXECUTE FUNCTION platform.raise_immutable();   -- also blocks the owner role by accident
```

### Other invariants in the database

- Published question versions are immutable: trigger rejects UPDATE on `question_versions` where `is_locked`.
- `question_answers` and `question_explanations` of a version referenced by an `IN_PROGRESS` attempt cannot change
  (scoring uses the snapshot; corrections create a new version and a re-score job).
- Demo rows: `CHECK` that demo questions never link to non-demo sources (and vice versa) to keep demo data quarantined.

## 12. Migration plan by milestone

Every migration is reversible or follows expand → migrate → contract. No migration drops or rewrites data in one
step. Each milestone's migrations ship with a migration test (upgrade from empty, downgrade one step, upgrade again,
and upgrade on a copy of the previous milestone's seeded schema).

| Milestone | Migrations |
| --- | --- |
| M1 Foundation | Extensions (`citext`, `pg_trgm`, `btree_gist`; `pgcrypto` not needed with PostgreSQL 18's native `uuidv7()`; `vector` moves to M4 because the Windows development PostgreSQL has no pgvector and nothing uses it before embeddings); schemas; DB roles and grants; `identity.*`; `platform.audit_logs` (+ immutability trigger), `feature_flags`, `system_settings`, `outbox_events`, `notifications`, `idempotency_keys` (0002); seed roles, privacy notice v1 (en/hi), feature flags (Gemini off) |
| M2 Catalogue and bank | 0003: `catalogue.*`, `syllabus.*`, `questions.*` (without `question_provenance`, which needs `documents.*`), `rights.question_sources`, `content_attributions`; RLS policies, `v_public_sources`, `source_allows_public`; demo seed (all `is_demo = true`). Moved by the M2 plan: solutions tables to M4 (written with AI-assisted explanations under review), bookmarks and notes to M7 (workspace) |
| M3 Ingestion and rights | `documents.*`; `rights.content_licenses`, `content_permissions`, `book_licenses`, `copyright_complaints`, `takedown_requests`, `content_review_history`; `solutions.answer_key_versions`; `review.review_queue`; `questions.question_provenance` FKs to documents |
| M4 AI and similarity | `ai.*`; FK `questions.question_topics.classification_id → ai.ai_classifications` (added `NOT VALID`, then validated); `similarity.question_embeddings` (HNSW), `question_minhash`, `question_similarities`; `documents.document_question_matches` |
| M5 Analytics | `analytics.analytics_snapshots`; verified-record views; `app_readonly_analytics` grants |
| M6 Mock engine | `mocks.*`; `attempts.*`; `app_exam` grants; benchmark-driven indexes |
| M7 Personalisation | `workspace.student_progress`, `offline_packs`; `ai.ai_generation_jobs` extensions |
| M8 Hardening | Only index/partition changes justified by load tests; retention jobs; no feature tables |

## 13. Retention (summary; full schedule in PRIVACY_AND_DPDP §8)

| Data | Retention |
| --- | --- |
| Pending under-18 accounts without consent | Deleted after 14 days (configurable) |
| Inactive accounts | Notice at 23 months of inactivity, deletion at 24 months (pending counsel) |
| `user_sessions` | Deleted 30 days after expiry/revocation |
| `idempotency_keys` | 48 hours |
| `ai_usage_logs` | 18 months (contains no personal data) |
| `audit_logs` | 7 years (pending counsel); personal fields minimised |
| Private uploads (mode A) | Until the user deletes them or the account is erased; originals purged from storage within 30 days of deletion |
