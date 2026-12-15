"""Catalogue, syllabus, sources and rights (base), question bank, and the database-level rights enforcement.

Revision ID: 0003_catalogue_questions_rights
Revises: 0002_idempotency_keys
Create Date: 2026-12-16

Matches DATABASE_DESIGN §3, §4, §5 (question_sources, content_attributions) and §11. Deferred, with reasons in
docs/milestones/M2_PLAN.md: question_provenance and the FK from sources to documents (M3, documents.* do not exist yet),
solutions (M4), workspace tables (M7), licences/permissions/complaints/takedowns (M3).

Row-level security: enabling RLS hides every row from a role without a policy, so app_rw gets an explicit allow-all
policy and app_public_ro gets the rights predicate. Public readers see only the published version of a question
whose every source allows public display in India, is approved and has not expired; soft-deleted rows never.
"""

from __future__ import annotations

import re

from alembic import op
from sqlalchemy import text

revision = "0003_catalogue_questions_rights"
down_revision = "0002_idempotency_keys"
branch_labels = None
depends_on = None

AUDIT = """created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid NULL REFERENCES identity.users(id)"""

SCHEMA_SQL = r"""
CREATE SCHEMA IF NOT EXISTS catalogue;
CREATE SCHEMA IF NOT EXISTS syllabus;
CREATE SCHEMA IF NOT EXISTS rights;
CREATE SCHEMA IF NOT EXISTS questions;

-- catalogue ----------------------------------------------------------------------------------------------------
CREATE TABLE catalogue.exam_categories (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  slug text NOT NULL CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(slug) <= 80),
  name_en text NOT NULL CHECK (char_length(name_en) BETWEEN 1 AND 200),
  name_hi text NULL CHECK (name_hi IS NULL OR char_length(name_hi) BETWEEN 1 AND 200),
  parent_id uuid NULL REFERENCES catalogue.exam_categories(id),
  sort_order int NOT NULL DEFAULT 0,
  is_demo boolean NOT NULL DEFAULT false,
  @AUDIT@,
  deleted_at timestamptz NULL,
  version integer NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX exam_categories_slug_uq ON catalogue.exam_categories (slug) WHERE deleted_at IS NULL;
CREATE INDEX exam_categories_parent_idx ON catalogue.exam_categories (parent_id);
CREATE TRIGGER exam_categories_updated_at BEFORE UPDATE ON catalogue.exam_categories FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE catalogue.exams (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  category_id uuid NOT NULL REFERENCES catalogue.exam_categories(id),
  slug text NOT NULL CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(slug) <= 80),
  name_en text NOT NULL CHECK (char_length(name_en) BETWEEN 1 AND 200),
  name_hi text NULL CHECK (name_hi IS NULL OR char_length(name_hi) BETWEEN 1 AND 200),
  short_name text NOT NULL CHECK (char_length(short_name) BETWEEN 1 AND 40),
  conducting_body text NOT NULL CHECK (char_length(conducting_body) BETWEEN 1 AND 200),
  official_url text NULL CHECK (official_url IS NULL OR official_url ~ '^https://'),
  support_level text NOT NULL DEFAULT 'CATALOGUE_ONLY' CHECK (support_level IN ('CATALOGUE_ONLY','PARTIAL','FULL')),
  languages text[] NOT NULL DEFAULT '{en}' CHECK (languages <@ ARRAY['en','hi']::text[] AND cardinality(languages) >= 1),
  likely_under_18_audience boolean NOT NULL DEFAULT false,
  description_md text NULL CHECK (description_md IS NULL OR char_length(description_md) <= 5000),
  is_demo boolean NOT NULL DEFAULT false,
  @AUDIT@,
  deleted_at timestamptz NULL,
  version integer NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX exams_slug_uq ON catalogue.exams (slug) WHERE deleted_at IS NULL;
CREATE INDEX exams_category_idx ON catalogue.exams (category_id);
CREATE INDEX exams_support_idx ON catalogue.exams (support_level);
CREATE TRIGGER exams_updated_at BEFORE UPDATE ON catalogue.exams FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE catalogue.exam_patterns (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  exam_id uuid NOT NULL REFERENCES catalogue.exams(id),
  valid_from_year smallint NOT NULL CHECK (valid_from_year BETWEEN 1950 AND 2100),
  valid_to_year smallint NULL CHECK (valid_to_year IS NULL OR valid_to_year BETWEEN 1950 AND 2100),
  duration_minutes smallint NOT NULL CHECK (duration_minutes > 0),
  total_marks numeric(7,2) NOT NULL CHECK (total_marks > 0),
  official_marking_scheme jsonb NOT NULL,
  marking_scheme_schema_version smallint NOT NULL,
  source_reference text NOT NULL CHECK (char_length(source_reference) BETWEEN 1 AND 500),
  @AUDIT@,
  version integer NOT NULL DEFAULT 1,
  CHECK (valid_to_year IS NULL OR valid_to_year >= valid_from_year),
  EXCLUDE USING gist (exam_id WITH =, int4range(valid_from_year, coalesce(valid_to_year, 9999), '[]') WITH &&)
);
CREATE INDEX exam_patterns_exam_idx ON catalogue.exam_patterns (exam_id);
CREATE TRIGGER exam_patterns_updated_at BEFORE UPDATE ON catalogue.exam_patterns FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE catalogue.exam_sections (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  pattern_id uuid NOT NULL REFERENCES catalogue.exam_patterns(id) ON DELETE CASCADE,
  code text NOT NULL CHECK (code ~ '^[A-Z0-9_-]{1,20}$'),
  name_en text NOT NULL CHECK (char_length(name_en) BETWEEN 1 AND 200),
  name_hi text NULL,
  sort_order int NOT NULL DEFAULT 0,
  question_count smallint NULL CHECK (question_count IS NULL OR question_count > 0),
  marks numeric(7,2) NULL,
  time_limit_minutes smallint NULL CHECK (time_limit_minutes IS NULL OR time_limit_minutes > 0),
  UNIQUE (pattern_id, code)
);

CREATE TABLE catalogue.question_papers (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  exam_id uuid NOT NULL REFERENCES catalogue.exams(id),
  pattern_id uuid NULL REFERENCES catalogue.exam_patterns(id),
  year smallint NOT NULL CHECK (year BETWEEN 1950 AND 2100),
  paper_code text NOT NULL CHECK (paper_code ~ '^[A-Za-z0-9_-]{1,20}$'),
  shift text NULL CHECK (shift IS NULL OR char_length(shift) BETWEEN 1 AND 40),
  session text NULL CHECK (session IS NULL OR char_length(session) BETWEEN 1 AND 40),
  set_label text NULL CHECK (set_label IS NULL OR char_length(set_label) BETWEEN 1 AND 40),
  exam_date date NULL,
  language text NOT NULL DEFAULT 'en' CHECK (language IN ('en','hi')),
  expected_question_count smallint NULL CHECK (expected_question_count IS NULL OR expected_question_count > 0),
  expected_marks numeric(7,2) NULL,
  official_paper_source_id uuid NULL,
  official_key_status text NOT NULL DEFAULT 'NONE' CHECK (official_key_status IN ('NONE','PROVISIONAL','FINAL')),
  is_demo boolean NOT NULL DEFAULT false,
  @AUDIT@,
  deleted_at timestamptz NULL,
  version integer NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX question_papers_identity_uq ON catalogue.question_papers
  (exam_id, year, paper_code, coalesce(shift, ''), coalesce(session, ''), coalesce(set_label, '')) WHERE deleted_at IS NULL;
CREATE INDEX question_papers_exam_year_idx ON catalogue.question_papers (exam_id, year DESC);
CREATE INDEX question_papers_pattern_idx ON catalogue.question_papers (pattern_id);
CREATE TRIGGER question_papers_updated_at BEFORE UPDATE ON catalogue.question_papers FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

-- syllabus -----------------------------------------------------------------------------------------------------
CREATE TABLE syllabus.syllabus_versions (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(slug) <= 80),
  title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
  effective_from_year smallint NOT NULL CHECK (effective_from_year BETWEEN 1950 AND 2100),
  effective_to_year smallint NULL,
  source_reference text NOT NULL CHECK (char_length(source_reference) BETWEEN 1 AND 500),
  status text NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','ACTIVE','RETIRED')),
  is_demo boolean NOT NULL DEFAULT false,
  @AUDIT@,
  version integer NOT NULL DEFAULT 1,
  CHECK (effective_to_year IS NULL OR effective_to_year >= effective_from_year)
);
CREATE TRIGGER syllabus_versions_updated_at BEFORE UPDATE ON syllabus.syllabus_versions FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE syllabus.subjects (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  syllabus_version_id uuid NOT NULL REFERENCES syllabus.syllabus_versions(id) ON DELETE CASCADE,
  code text NOT NULL CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(code) <= 60),
  node_key text NOT NULL,
  name_en text NOT NULL CHECK (char_length(name_en) BETWEEN 1 AND 200),
  name_hi text NULL,
  sort_order int NOT NULL DEFAULT 0,
  @AUDIT@,
  version integer NOT NULL DEFAULT 1,
  UNIQUE (syllabus_version_id, code),
  UNIQUE (syllabus_version_id, node_key)
);
CREATE TABLE syllabus.chapters (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  subject_id uuid NOT NULL REFERENCES syllabus.subjects(id) ON DELETE CASCADE,
  code text NOT NULL CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(code) <= 60),
  node_key text NOT NULL,
  name_en text NOT NULL CHECK (char_length(name_en) BETWEEN 1 AND 200),
  name_hi text NULL,
  sort_order int NOT NULL DEFAULT 0,
  @AUDIT@,
  version integer NOT NULL DEFAULT 1,
  UNIQUE (subject_id, code)
);
CREATE TABLE syllabus.topics (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  chapter_id uuid NOT NULL REFERENCES syllabus.chapters(id) ON DELETE CASCADE,
  code text NOT NULL CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(code) <= 60),
  node_key text NOT NULL,
  name_en text NOT NULL CHECK (char_length(name_en) BETWEEN 1 AND 200),
  name_hi text NULL,
  sort_order int NOT NULL DEFAULT 0,
  @AUDIT@,
  version integer NOT NULL DEFAULT 1,
  UNIQUE (chapter_id, code)
);
CREATE TABLE syllabus.subtopics (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  topic_id uuid NOT NULL REFERENCES syllabus.topics(id) ON DELETE CASCADE,
  code text NOT NULL CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND char_length(code) <= 60),
  node_key text NOT NULL,
  name_en text NOT NULL CHECK (char_length(name_en) BETWEEN 1 AND 200),
  name_hi text NULL,
  sort_order int NOT NULL DEFAULT 0,
  @AUDIT@,
  version integer NOT NULL DEFAULT 1,
  UNIQUE (topic_id, code)
);
CREATE INDEX chapters_subject_idx ON syllabus.chapters (subject_id);
CREATE INDEX topics_chapter_idx ON syllabus.topics (chapter_id);
CREATE INDEX subtopics_topic_idx ON syllabus.subtopics (topic_id);

CREATE TABLE syllabus.exam_syllabus_mappings (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  exam_id uuid NOT NULL REFERENCES catalogue.exams(id),
  syllabus_version_id uuid NOT NULL REFERENCES syllabus.syllabus_versions(id),
  is_active boolean NOT NULL,
  @AUDIT@,
  UNIQUE (exam_id, syllabus_version_id)
);
CREATE UNIQUE INDEX exam_syllabus_active_uq ON syllabus.exam_syllabus_mappings (exam_id) WHERE is_active;
CREATE INDEX exam_syllabus_version_idx ON syllabus.exam_syllabus_mappings (syllabus_version_id);

CREATE TABLE syllabus.syllabus_node_mappings (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  from_node_type text NOT NULL CHECK (from_node_type IN ('SUBJECT','CHAPTER','TOPIC','SUBTOPIC')),
  from_node_id uuid NOT NULL,
  to_node_type text NOT NULL CHECK (to_node_type IN ('SUBJECT','CHAPTER','TOPIC','SUBTOPIC')),
  to_node_id uuid NOT NULL,
  relation text NOT NULL CHECK (relation IN ('SAME','RENAMED','SPLIT_INTO','MERGED_INTO','REMOVED')),
  @AUDIT@,
  UNIQUE (from_node_id, to_node_id)
);
CREATE INDEX syllabus_node_mappings_to_idx ON syllabus.syllabus_node_mappings (to_node_id);

-- Coverage per paper (optionally per subject), recomputed only from verified records (spec E2).
CREATE TABLE catalogue.exam_coverage (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  exam_id uuid NOT NULL REFERENCES catalogue.exams(id),
  paper_id uuid NOT NULL REFERENCES catalogue.question_papers(id),
  subject_id uuid NULL REFERENCES syllabus.subjects(id),
  status text NOT NULL CHECK (status IN ('NOT_AVAILABLE','NOT_YET_IMPORTED','EXTRACTION_FAILED','UNDER_REVIEW',
    'PARTIALLY_AVAILABLE','VERIFIED')),
  questions_expected smallint NULL CHECK (questions_expected IS NULL OR questions_expected > 0),
  questions_extracted smallint NOT NULL DEFAULT 0 CHECK (questions_extracted >= 0),
  questions_verified smallint NOT NULL DEFAULT 0 CHECK (questions_verified >= 0),
  official_answers_count smallint NOT NULL DEFAULT 0 CHECK (official_answers_count >= 0),
  official_solutions_count smallint NOT NULL DEFAULT 0 CHECK (official_solutions_count >= 0),
  missing_notes text NULL CHECK (missing_notes IS NULL OR char_length(missing_notes) <= 2000),
  last_recomputed_at timestamptz NOT NULL,
  @AUDIT@,
  version integer NOT NULL DEFAULT 1,
  CHECK (status <> 'VERIFIED' OR (questions_expected IS NOT NULL AND questions_verified = questions_expected))
);
CREATE UNIQUE INDEX exam_coverage_paper_subject_uq ON catalogue.exam_coverage
  (paper_id, coalesce(subject_id, '00000000-0000-0000-0000-000000000000'::uuid));
CREATE INDEX exam_coverage_exam_status_idx ON catalogue.exam_coverage (exam_id, status);
CREATE INDEX exam_coverage_subject_idx ON catalogue.exam_coverage (subject_id);
CREATE TRIGGER exam_coverage_updated_at BEFORE UPDATE ON catalogue.exam_coverage FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

-- rights (base) ------------------------------------------------------------------------------------------------
CREATE TABLE rights.question_sources (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  source_kind text NOT NULL CHECK (source_kind IN ('EXAM_AUTHORITY','PUBLISHER_BOOK','OPEN_LICENSED','PUBLIC_DOMAIN',
    'EXAMVERSE_ORIGINAL','STUDENT_UPLOAD','OTHER')),
  name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 300),
  content_owner text NULL, author text NULL, publisher text NULL,
  owner_contact_name text NULL, owner_contact_email citext NULL, owner_contact_address text NULL,
  official_url text NULL CHECK (official_url IS NULL OR official_url ~ '^https?://'),
  source_document_id uuid NULL,
  isbn text NULL, publication_date date NULL,
  copyright_status text NULL,
  licence_name text NULL,
  licence_url text NULL CHECK (licence_url IS NULL OR licence_url ~ '^https?://'),
  licence_version text NULL,
  permission_document_key text NULL,
  site_policy_text text NULL, site_policy_url text NULL, site_policy_captured_at timestamptz NULL,
  allows_commercial_use boolean NOT NULL DEFAULT false,
  allows_public_display boolean NOT NULL DEFAULT false,
  allows_redistribution boolean NOT NULL DEFAULT false,
  allows_ai_processing boolean NOT NULL DEFAULT false,
  allows_derivatives boolean NOT NULL DEFAULT false,
  geographic_scope text[] NOT NULL DEFAULT '{}',
  attribution_text text NULL CHECK (attribution_text IS NULL OR char_length(attribution_text) <= 1000),
  rights_status text NOT NULL DEFAULT 'RIGHTS_UNKNOWN' CHECK (rights_status IN ('PUBLIC_DOMAIN_VERIFIED','OPEN_LICENSE_VERIFIED',
    'OFFICIAL_PERMISSION_VERIFIED','COMMERCIAL_LICENSE_VERIFIED','PERSONAL_PRIVATE_USE','PRIVATE_PROCESSING_ONLY',
    'RIGHTS_UNKNOWN','RIGHTS_REJECTED','TAKEDOWN_PENDING','REMOVED')),
  rights_expires_at timestamptz NULL,
  legal_signoff_ref text NULL,
  approved_by uuid NULL REFERENCES identity.users(id),
  approved_at timestamptz NULL,
  owner_user_id uuid NULL REFERENCES identity.users(id),
  is_demo boolean NOT NULL DEFAULT false,
  @AUDIT@,
  deleted_at timestamptz NULL,
  version integer NOT NULL DEFAULT 1,
  CHECK (rights_status NOT IN ('PUBLIC_DOMAIN_VERIFIED','OPEN_LICENSE_VERIFIED','OFFICIAL_PERMISSION_VERIFIED','COMMERCIAL_LICENSE_VERIFIED')
         OR (approved_by IS NOT NULL AND approved_at IS NOT NULL AND (permission_document_key IS NOT NULL OR licence_url IS NOT NULL))),
  CHECK (source_kind <> 'STUDENT_UPLOAD' OR rights_status = 'PERSONAL_PRIVATE_USE'),
  CHECK (cardinality(geographic_scope) <= 50)
);
CREATE INDEX question_sources_status_idx ON rights.question_sources (rights_status);
CREATE INDEX question_sources_expiry_idx ON rights.question_sources (rights_expires_at) WHERE rights_expires_at IS NOT NULL;
CREATE INDEX question_sources_owner_idx ON rights.question_sources (owner_user_id) WHERE owner_user_id IS NOT NULL;
CREATE TRIGGER question_sources_updated_at BEFORE UPDATE ON rights.question_sources FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();
ALTER TABLE catalogue.question_papers ADD CONSTRAINT question_papers_official_source_fk
  FOREIGN KEY (official_paper_source_id) REFERENCES rights.question_sources(id);
CREATE INDEX question_papers_source_idx ON catalogue.question_papers (official_paper_source_id);

CREATE TABLE rights.content_attributions (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  source_id uuid NOT NULL REFERENCES rights.question_sources(id),
  language text NOT NULL CHECK (language IN ('en','hi')),
  template_text text NOT NULL CHECK (char_length(template_text) BETWEEN 1 AND 1000),
  placement text NOT NULL CHECK (placement IN ('QUESTION_FOOTER','PAPER_HEADER','SOLUTION_FOOTER','ASSET_CAPTION')),
  @AUDIT@,
  UNIQUE (source_id, language, placement)
);

-- questions ----------------------------------------------------------------------------------------------------
CREATE TABLE questions.question_passages (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  exam_id uuid NOT NULL REFERENCES catalogue.exams(id),
  title text NULL CHECK (title IS NULL OR char_length(title) <= 300),
  body_markdown text NOT NULL CHECK (char_length(body_markdown) BETWEEN 1 AND 50000),
  original_language text NOT NULL CHECK (original_language IN ('en','hi')),
  visibility_scope text NOT NULL CHECK (visibility_scope IN ('BANK','ADMIN_PRIVATE','OWNER_PRIVATE')),
  owner_user_id uuid NULL REFERENCES identity.users(id),
  is_demo boolean NOT NULL DEFAULT false,
  @AUDIT@,
  deleted_at timestamptz NULL,
  version integer NOT NULL DEFAULT 1,
  CHECK ((visibility_scope = 'OWNER_PRIVATE') = (owner_user_id IS NOT NULL))
);
CREATE INDEX question_passages_exam_idx ON questions.question_passages (exam_id);
CREATE TRIGGER question_passages_updated_at BEFORE UPDATE ON questions.question_passages FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE questions.questions (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  exam_id uuid NOT NULL REFERENCES catalogue.exams(id),
  paper_id uuid NULL REFERENCES catalogue.question_papers(id),
  question_number text NULL CHECK (question_number IS NULL OR char_length(question_number) BETWEEN 1 AND 20),
  section_id uuid NULL REFERENCES catalogue.exam_sections(id),
  passage_id uuid NULL REFERENCES questions.question_passages(id),
  question_type text NOT NULL CHECK (question_type IN ('MCQ','MSQ','NAT','ASSERTION_REASON','MATCH','MATRIX_MATCH',
    'PASSAGE_SET_ITEM','CASE_STUDY_ITEM','FILL_BLANK','TRUE_FALSE','DESCRIPTIVE','CODING')),
  presentation_tags text[] NOT NULL DEFAULT '{}' CHECK (presentation_tags <@ ARRAY['DIAGRAM','IMAGE','GRAPH','TABLE']::text[]),
  origin text NOT NULL CHECK (origin IN ('OFFICIAL_PYQ','LICENSED','EXPERT_VERIFIED','AI_GENERATED','PRIVATE_UPLOAD')),
  visibility_scope text NOT NULL CHECK (visibility_scope IN ('BANK','ADMIN_PRIVATE','OWNER_PRIVATE')),
  owner_user_id uuid NULL REFERENCES identity.users(id),
  publication_status text NOT NULL DEFAULT 'DRAFT' CHECK (publication_status IN ('DRAFT','IN_REVIEW','APPROVED','PUBLISHED',
    'WITHDRAWN','DROPPED_BY_AUTHORITY')),
  verification_status text NOT NULL DEFAULT 'UNVERIFIED' CHECK (verification_status IN ('UNVERIFIED','VERIFIED','REJECTED')),
  current_version_id uuid NULL,
  published_version_id uuid NULL,
  difficulty text NULL CHECK (difficulty IN ('EASY','MEDIUM','HARD')),
  marks numeric(5,2) NULL CHECK (marks IS NULL OR marks >= 0),
  negative_marks numeric(5,2) NULL CHECK (negative_marks IS NULL OR negative_marks >= 0),
  is_bonus boolean NOT NULL DEFAULT false,
  published_at timestamptz NULL,
  published_by uuid NULL REFERENCES identity.users(id),
  is_demo boolean NOT NULL DEFAULT false,
  @AUDIT@,
  deleted_at timestamptz NULL,
  version integer NOT NULL DEFAULT 1,
  CHECK ((visibility_scope = 'OWNER_PRIVATE') = (owner_user_id IS NOT NULL)),
  CHECK (origin <> 'PRIVATE_UPLOAD' OR visibility_scope = 'OWNER_PRIVATE'),
  CHECK (publication_status <> 'PUBLISHED' OR (visibility_scope = 'BANK' AND published_version_id IS NOT NULL
         AND published_at IS NOT NULL AND verification_status = 'VERIFIED')),
  CHECK (origin <> 'OFFICIAL_PYQ' OR paper_id IS NOT NULL)
);
CREATE UNIQUE INDEX questions_paper_number_uq ON questions.questions (paper_id, question_number)
  WHERE paper_id IS NOT NULL AND question_number IS NOT NULL AND deleted_at IS NULL;
CREATE INDEX questions_exam_status_idx ON questions.questions (exam_id, publication_status);
CREATE INDEX questions_paper_idx ON questions.questions (paper_id);
CREATE INDEX questions_owner_idx ON questions.questions (owner_user_id) WHERE owner_user_id IS NOT NULL;
CREATE INDEX questions_type_idx ON questions.questions (question_type);
CREATE INDEX questions_origin_idx ON questions.questions (origin);
CREATE INDEX questions_passage_idx ON questions.questions (passage_id);
CREATE INDEX questions_section_idx ON questions.questions (section_id);
CREATE INDEX questions_published_idx ON questions.questions (published_at DESC, id) WHERE publication_status = 'PUBLISHED';
CREATE TRIGGER questions_updated_at BEFORE UPDATE ON questions.questions FOR EACH ROW EXECUTE FUNCTION platform.set_updated_at();

CREATE TABLE questions.question_versions (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  question_id uuid NOT NULL REFERENCES questions.questions(id),
  version_no int NOT NULL CHECK (version_no >= 1),
  original_language text NOT NULL CHECK (original_language IN ('en','hi')),
  stem_markdown text NOT NULL CHECK (char_length(stem_markdown) BETWEEN 1 AND 20000),
  original_format_payload jsonb NULL,
  answer_spec jsonb NOT NULL,
  answer_spec_schema_version smallint NOT NULL,
  content_hash bytea NOT NULL CHECK (octet_length(content_hash) = 32),
  change_reason text NULL CHECK (change_reason IS NULL OR char_length(change_reason) <= 500),
  is_locked boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  created_by uuid NULL REFERENCES identity.users(id),
  UNIQUE (question_id, version_no)
);
CREATE INDEX question_versions_hash_idx ON questions.question_versions (content_hash);
ALTER TABLE questions.questions ADD CONSTRAINT questions_current_version_fk
  FOREIGN KEY (current_version_id) REFERENCES questions.question_versions(id) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE questions.questions ADD CONSTRAINT questions_published_version_fk
  FOREIGN KEY (published_version_id) REFERENCES questions.question_versions(id);
CREATE INDEX questions_current_version_idx ON questions.questions (current_version_id);
CREATE INDEX questions_published_version_idx ON questions.questions (published_version_id);

CREATE TABLE questions.question_options (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  question_version_id uuid NOT NULL REFERENCES questions.question_versions(id) ON DELETE CASCADE,
  label text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 10),
  side text NULL CHECK (side IN ('LEFT','RIGHT')),
  body_markdown text NOT NULL CHECK (char_length(body_markdown) BETWEEN 1 AND 5000),
  sort_order int NOT NULL
);
CREATE UNIQUE INDEX question_options_label_uq ON questions.question_options (question_version_id, coalesce(side, ''), label);
CREATE INDEX question_options_version_idx ON questions.question_options (question_version_id, sort_order);

CREATE TABLE questions.question_answers (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  question_version_id uuid NOT NULL REFERENCES questions.question_versions(id) ON DELETE CASCADE,
  key_kind text NOT NULL CHECK (key_kind IN ('OFFICIAL_PROVISIONAL','OFFICIAL_FINAL','LICENSED','EXPERT')),
  answer_value jsonb NOT NULL,
  schema_version smallint NOT NULL,
  source_id uuid NULL REFERENCES rights.question_sources(id),
  is_authoritative boolean NOT NULL,
  @AUDIT@
);
CREATE UNIQUE INDEX question_answers_authoritative_uq ON questions.question_answers (question_version_id) WHERE is_authoritative;
CREATE INDEX question_answers_version_idx ON questions.question_answers (question_version_id);
CREATE INDEX question_answers_source_idx ON questions.question_answers (source_id);

CREATE TABLE questions.question_languages (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  question_version_id uuid NOT NULL REFERENCES questions.question_versions(id) ON DELETE CASCADE,
  language text NOT NULL CHECK (language IN ('en','hi')),
  stem_markdown text NOT NULL CHECK (char_length(stem_markdown) BETWEEN 1 AND 20000),
  options_markdown jsonb NOT NULL DEFAULT '{}',
  is_original boolean NOT NULL,
  translation_origin text NOT NULL CHECK (translation_origin IN ('OFFICIAL','HUMAN','AI_REVIEWED')),
  UNIQUE (question_version_id, language)
);

CREATE TABLE questions.question_assets (
  id uuid PRIMARY KEY DEFAULT uuidv7(),
  question_id uuid NULL REFERENCES questions.questions(id),
  passage_id uuid NULL REFERENCES questions.question_passages(id),
  kind text NOT NULL CHECK (kind IN ('IMAGE','DIAGRAM','GRAPH','TABLE_IMAGE','TABLE_HTML')),
  object_key text NULL CHECK (object_key IS NULL OR object_key ~ '^[a-z0-9/._-]{1,300}$'),
  content_type text NULL CHECK (content_type IS NULL OR content_type IN ('image/png','image/jpeg','image/webp')),
  table_html text NULL CHECK (table_html IS NULL OR char_length(table_html) <= 100000),
  alt_text_en text NOT NULL CHECK (char_length(alt_text_en) BETWEEN 1 AND 1000),
  alt_text_hi text NULL,
  width_px int NULL CHECK (width_px IS NULL OR width_px > 0),
  height_px int NULL CHECK (height_px IS NULL OR height_px > 0),
  perceptual_hash bytea NULL,
  source_id uuid NULL REFERENCES rights.question_sources(id),
  sort_order int NOT NULL DEFAULT 0,
  @AUDIT@,
  CHECK (question_id IS NOT NULL OR passage_id IS NOT NULL),
  CHECK ((kind = 'TABLE_HTML') = (table_html IS NOT NULL)),
  CHECK ((kind = 'TABLE_HTML') OR (object_key IS NOT NULL AND content_type IS NOT NULL))
);
CREATE INDEX question_assets_question_idx ON questions.question_assets (question_id);
CREATE INDEX question_assets_passage_idx ON questions.question_assets (passage_id);
CREATE INDEX question_assets_source_idx ON questions.question_assets (source_id);
CREATE INDEX question_assets_phash_idx ON questions.question_assets (perceptual_hash);

CREATE TABLE questions.question_topics (
  question_id uuid NOT NULL REFERENCES questions.questions(id) ON DELETE CASCADE,
  node_type text NOT NULL CHECK (node_type IN ('SUBJECT','CHAPTER','TOPIC','SUBTOPIC')),
  node_id uuid NOT NULL,
  weight numeric(4,3) NOT NULL CHECK (weight > 0 AND weight <= 1),
  status text NOT NULL CHECK (status IN ('SUGGESTED','APPROVED','REJECTED')),
  classification_id uuid NULL,
  approved_by uuid NULL REFERENCES identity.users(id),
  approved_at timestamptz NULL,
  PRIMARY KEY (question_id, node_type, node_id),
  CHECK (status <> 'APPROVED' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL))
);
CREATE INDEX question_topics_node_idx ON questions.question_topics (node_type, node_id) WHERE status = 'APPROVED';

CREATE TABLE questions.question_source_links (
  question_id uuid NOT NULL REFERENCES questions.questions(id) ON DELETE CASCADE,
  source_id uuid NOT NULL REFERENCES rights.question_sources(id),
  contribution text NOT NULL CHECK (contribution IN ('STEM','OPTIONS','ANSWER_KEY','ASSETS','TRANSLATION')),
  page_reference text NULL CHECK (page_reference IS NULL OR char_length(page_reference) <= 100),
  PRIMARY KEY (question_id, source_id, contribution)
);
CREATE INDEX question_source_links_source_idx ON questions.question_source_links (source_id);

-- invariants ---------------------------------------------------------------------------------------------------
CREATE FUNCTION questions.reject_locked_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN IF OLD.is_locked THEN RAISE EXCEPTION 'question version % is locked', OLD.id USING ERRCODE = 'insufficient_privilege'; END IF; IF TG_OP = 'DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$;
CREATE TRIGGER question_versions_locked BEFORE UPDATE OR DELETE ON questions.question_versions
  FOR EACH ROW EXECUTE FUNCTION questions.reject_locked_version();

CREATE FUNCTION questions.reject_locked_child() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE vid uuid := CASE WHEN TG_OP = 'INSERT' THEN NEW.question_version_id ELSE OLD.question_version_id END; BEGIN IF EXISTS (SELECT 1 FROM questions.question_versions v WHERE v.id = vid AND v.is_locked) THEN RAISE EXCEPTION 'question version % is locked', vid USING ERRCODE = 'insufficient_privilege'; END IF; IF TG_OP = 'DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$;
CREATE TRIGGER question_options_locked BEFORE INSERT OR UPDATE OR DELETE ON questions.question_options
  FOR EACH ROW EXECUTE FUNCTION questions.reject_locked_child();
CREATE TRIGGER question_answers_locked BEFORE INSERT OR UPDATE OR DELETE ON questions.question_answers
  FOR EACH ROW EXECUTE FUNCTION questions.reject_locked_child();
CREATE TRIGGER question_languages_locked BEFORE INSERT OR UPDATE OR DELETE ON questions.question_languages
  FOR EACH ROW EXECUTE FUNCTION questions.reject_locked_child();

-- Demo content stays quarantined: demo questions only link to demo sources and the other way round.
CREATE FUNCTION questions.check_demo_link() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN IF (SELECT q.is_demo FROM questions.questions q WHERE q.id = NEW.question_id) IS DISTINCT FROM (SELECT s.is_demo FROM rights.question_sources s WHERE s.id = NEW.source_id) THEN RAISE EXCEPTION 'demo questions and real sources cannot be linked' USING ERRCODE = 'check_violation'; END IF; RETURN NEW; END $$;
CREATE TRIGGER question_source_links_demo BEFORE INSERT OR UPDATE ON questions.question_source_links
  FOR EACH ROW EXECUTE FUNCTION questions.check_demo_link();

-- rights enforcement (§11) ---------------------------------------------------------------------------------------
CREATE FUNCTION rights.source_allows_public(src uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = rights, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM rights.question_sources s WHERE s.id = src AND s.deleted_at IS NULL AND s.rights_status IN ('PUBLIC_DOMAIN_VERIFIED','OPEN_LICENSE_VERIFIED','OFFICIAL_PERMISSION_VERIFIED','COMMERCIAL_LICENSE_VERIFIED') AND s.allows_public_display AND 'IN' = ANY (s.geographic_scope) AND s.approved_by IS NOT NULL AND (s.rights_expires_at IS NULL OR s.rights_expires_at > now()))
$$;

CREATE FUNCTION questions.question_rights_allow_public(qid uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = questions, rights, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM questions.question_source_links l WHERE l.question_id = qid) AND NOT EXISTS (SELECT 1 FROM questions.question_source_links l WHERE l.question_id = qid AND NOT rights.source_allows_public(l.source_id))
$$;

CREATE FUNCTION questions.question_id_is_public(qid uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = questions, rights, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM questions.questions q WHERE q.id = qid AND q.deleted_at IS NULL AND q.visibility_scope = 'BANK' AND q.publication_status = 'PUBLISHED' AND q.published_version_id IS NOT NULL AND questions.question_rights_allow_public(q.id))
$$;

CREATE FUNCTION questions.version_is_public(vid uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = questions, rights, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM questions.questions q WHERE q.published_version_id = vid AND questions.question_id_is_public(q.id))
$$;

CREATE FUNCTION questions.passage_is_public(pid uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = questions, rights, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM questions.question_passages p WHERE p.id = pid AND p.deleted_at IS NULL AND p.visibility_scope = 'BANK') AND EXISTS (SELECT 1 FROM questions.questions q WHERE q.passage_id = pid AND questions.question_id_is_public(q.id))
$$;

CREATE FUNCTION rights.question_is_displayable(qv uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = questions, rights, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM questions.question_versions v JOIN questions.questions q ON q.id = v.question_id WHERE v.id = qv AND q.deleted_at IS NULL AND questions.question_rights_allow_public(q.id))
$$;

-- Attribution and source names that may be shown publicly, without contact details or evidence keys.
CREATE VIEW rights.v_public_sources WITH (security_barrier) AS
  SELECT s.id, s.source_kind, s.name, s.attribution_text, s.licence_name, s.licence_url, s.is_demo
  FROM rights.question_sources s WHERE rights.source_allows_public(s.id);
""".replace("@AUDIT@", AUDIT)

RLS_SQL = r"""
ALTER TABLE questions.questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions.question_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions.question_options ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions.question_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions.question_languages ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions.question_passages ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions.question_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions.question_topics ENABLE ROW LEVEL SECURITY;
ALTER TABLE questions.question_source_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalogue.exam_categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalogue.exams ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalogue.question_papers ENABLE ROW LEVEL SECURITY;

CREATE POLICY rw_all ON questions.questions FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON questions.question_versions FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON questions.question_options FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON questions.question_answers FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON questions.question_languages FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON questions.question_passages FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON questions.question_assets FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON questions.question_topics FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON questions.question_source_links FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON catalogue.exam_categories FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON catalogue.exams FOR ALL TO app_rw USING (true) WITH CHECK (true);
CREATE POLICY rw_all ON catalogue.question_papers FOR ALL TO app_rw USING (true) WITH CHECK (true);

CREATE POLICY public_read ON questions.questions FOR SELECT TO app_public_ro
  USING (deleted_at IS NULL AND visibility_scope = 'BANK' AND publication_status = 'PUBLISHED' AND published_version_id IS NOT NULL AND questions.question_rights_allow_public(id));
CREATE POLICY public_read ON questions.question_versions FOR SELECT TO app_public_ro USING (questions.version_is_public(id));
CREATE POLICY public_read ON questions.question_options FOR SELECT TO app_public_ro USING (questions.version_is_public(question_version_id));
CREATE POLICY public_read ON questions.question_answers FOR SELECT TO app_public_ro
  USING (is_authoritative AND questions.version_is_public(question_version_id) AND (source_id IS NULL OR rights.source_allows_public(source_id)));
CREATE POLICY public_read ON questions.question_languages FOR SELECT TO app_public_ro USING (questions.version_is_public(question_version_id));
CREATE POLICY public_read ON questions.question_passages FOR SELECT TO app_public_ro USING (questions.passage_is_public(id));
CREATE POLICY public_read ON questions.question_assets FOR SELECT TO app_public_ro
  USING ((source_id IS NULL OR rights.source_allows_public(source_id)) AND ((question_id IS NOT NULL AND questions.question_id_is_public(question_id)) OR (question_id IS NULL AND questions.passage_is_public(passage_id))));
CREATE POLICY public_read ON questions.question_topics FOR SELECT TO app_public_ro USING (status = 'APPROVED' AND questions.question_id_is_public(question_id));
CREATE POLICY public_read ON questions.question_source_links FOR SELECT TO app_public_ro USING (questions.question_id_is_public(question_id));
CREATE POLICY public_read ON catalogue.exam_categories FOR SELECT TO app_public_ro USING (deleted_at IS NULL);
CREATE POLICY public_read ON catalogue.exams FOR SELECT TO app_public_ro USING (deleted_at IS NULL);
CREATE POLICY public_read ON catalogue.question_papers FOR SELECT TO app_public_ro USING (deleted_at IS NULL);
"""

GRANTS_SQL = r"""
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA rights, questions FROM PUBLIC;
GRANT USAGE ON SCHEMA catalogue, syllabus, rights, questions TO app_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA catalogue, syllabus, rights, questions TO app_rw;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA rights, questions TO app_rw;
GRANT USAGE ON SCHEMA catalogue, syllabus, rights, questions TO app_public_ro;
GRANT SELECT ON catalogue.exam_categories, catalogue.exams, catalogue.exam_patterns, catalogue.exam_sections,
  catalogue.question_papers, catalogue.exam_coverage TO app_public_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA syllabus TO app_public_ro;
GRANT SELECT ON questions.questions, questions.question_versions, questions.question_options, questions.question_answers,
  questions.question_languages, questions.question_passages, questions.question_assets, questions.question_topics,
  questions.question_source_links TO app_public_ro;
GRANT SELECT ON rights.v_public_sources TO app_public_ro;
GRANT EXECUTE ON FUNCTION rights.source_allows_public(uuid), questions.question_rights_allow_public(uuid),
  questions.question_id_is_public(uuid), questions.version_is_public(uuid), questions.passage_is_public(uuid) TO app_public_ro;
"""


def _exec_script(sql: str) -> None:
    """asyncpg prepares each statement, so scripts are split on semicolons that end a line.
    Function bodies keep their inner semicolons mid-line."""
    for stmt in re.split(r";\s*\n", sql):
        cleaned = "\n".join(line for line in stmt.splitlines() if not line.strip().startswith("--")).strip()
        if cleaned:
            op.execute(text(cleaned.rstrip(";")))


def upgrade() -> None:
    _exec_script(SCHEMA_SQL)
    _exec_script(RLS_SQL)
    _exec_script(GRANTS_SQL)


def downgrade() -> None:
    # Drops only what this revision created; identity and platform are untouched.
    for schema in ("questions", "rights", "syllabus", "catalogue"):
        op.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))  # constant names defined in this file
