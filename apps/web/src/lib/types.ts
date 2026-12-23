// Response shapes of the ExamVerse API (see apps/api/src/examverse/schemas.py).

export type Role = "STUDENT" | "REVIEWER" | "ADMIN";
export type QType = "MCQ" | "MSQ" | "NAT";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  status: string;
}

export interface TokenOut {
  access_token: string;
  user: User;
}

export interface RegisterOut {
  status: string;
  message: string;
  access_token?: string | null;
  user?: User | null;
}

export interface Chapter {
  id: string;
  name: string;
}

export interface Subject {
  id: string;
  name: string;
  chapters: Chapter[];
}

export interface Paper {
  id: string;
  year: number;
  session: string;
  title: string;
  expected_questions: number;
  coverage: string;
  is_demo: boolean;
  published_questions: number;
}

export interface ExamSummary {
  id: string;
  slug: string;
  name: string;
  category: string;
  conducting_body: string;
  description: string;
  duration_minutes: number;
  is_demo: boolean;
  published_questions: number;
  papers: number;
}

export interface ExamDetail extends ExamSummary {
  marking: Record<string, string>;
  subjects: Subject[];
  paper_list: Paper[];
}

export interface Option {
  key: string;
  text: string;
}

export interface Solution {
  id: string;
  origin: string;
  body: string;
  provider: string | null;
  model: string | null;
  verified: boolean;
}

export interface QuestionCard {
  id: string;
  exam_slug: string;
  qtype: QType;
  stem: string;
  options: Option[];
  marks: string;
  negative_marks: string;
  difficulty: string | null;
  origin: string;
  status: string;
  year: number | null;
  paper_title: string | null;
  number: number | null;
  chapters: string[];
  subject: string | null;
  source: string | null;
  attribution: string | null;
  is_demo: boolean;
  repeats: number;
  bookmarked: boolean;
}

export interface Similar {
  id: string;
  category: string;
  score: string;
  year: number | null;
  paper_title: string | null;
  stem: string;
}

export interface AnswerSpec {
  type: QType;
  correct?: string | string[];
  min?: string;
  max?: string;
}

export interface QuestionDetail extends QuestionCard {
  answer_spec: AnswerSpec | null;
  solutions: Solution[];
  similar: Similar[];
}

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
  total: number;
}

export interface CheckResult {
  correct: boolean;
  answer_spec: AnswerSpec;
  solutions: Solution[];
}

export type Answer = { choice?: string; choices?: string[]; value?: string };

export interface ExamAnalytics {
  exam: { slug: string; name: string; is_demo: boolean };
  completeness: {
    papers_total: number;
    papers_verified: number;
    years_covered: number[];
    questions: number;
    questions_expected: number;
    questions_classified: number;
    completeness: number;
    last_updated: string | null;
    insufficient: boolean;
  };
  chapters: { subject: string; chapter: string; questions: number; years: number[]; share: number }[];
  year_subject: { year: number; subjects: Record<string, number> }[];
  per_year: { year: number; questions: number; marks: number }[];
  types: Record<string, number>;
  difficulty: Record<string, number>;
  repetition: Record<string, number>;
  most_repeated_chapters: { chapter: string; links: number }[];
}

export interface GroupStat {
  id?: string;
  name: string;
  attempted: number;
  correct: number;
  total: number;
  accuracy: number | null;
}

export interface StudentAnalytics {
  attempts: {
    attempt_id: string;
    title: string;
    exam: string;
    submitted_at: string | null;
    score: number;
    max_score: number;
    accuracy: number | null;
  }[];
  chapters: GroupStat[];
  weak: GroupStat[];
  strong: GroupStat[];
  questions_attempted: number;
  avg_seconds_per_question: number | null;
}

export interface MockOut {
  id: string;
  title: string;
  exam_slug: string;
  exam_name: string;
  duration_seconds: number;
  question_count: number;
  negative_marking: boolean;
  created_at: string;
  config: Record<string, unknown>;
  live_attempt_id: string | null;
  attempts: number;
}

export interface AttemptQuestion {
  position: number;
  id: string;
  qtype: QType;
  stem: string;
  options: Option[];
  marks: string;
  negative_marks: string;
  subject: string | null;
  origin: string;
  is_demo: boolean;
}

export interface ResponseState {
  question_id: string;
  answer: Answer | null;
  marked: boolean;
  visited: boolean;
  time_spent_ms: number;
}

export interface AttemptState {
  id: string;
  mock_id: string;
  title: string;
  status: string;
  started_at: string;
  deadline: string;
  server_now: string;
  version: number;
  negative_marking: boolean;
  questions: AttemptQuestion[];
  responses: ResponseState[];
  device_token: string | null;
  write_access: boolean;
}

export interface SaveAck {
  version: number;
  saved_at: string;
}

export interface QuestionResult {
  position: number;
  question: QuestionDetail;
  answer: Answer | null;
  status: "correct" | "incorrect" | "unattempted";
  marks: string;
  time_spent_ms: number;
}

export interface ResultOut {
  attempt_id: string;
  mock_id: string;
  title: string;
  submitted_at: string;
  auto_submitted: boolean;
  score: string;
  max_score: string;
  correct: number;
  incorrect: number;
  unattempted: number;
  negative: string;
  accuracy: number | null;
  time_spent_ms: number;
  subjects: GroupStat[];
  chapters: GroupStat[];
  questions: QuestionResult[];
  revise: string[];
}

export interface AttemptRow {
  id: string;
  mock_id: string;
  title: string;
  status: string;
  started_at: string;
  deadline: string;
  submitted_at: string | null;
  score: number | null;
  max_score: number | null;
}

export interface Extracted {
  id: string;
  number: number;
  page: number;
  stem: string;
  options: Option[];
  has_key: boolean;
  match_category: string;
  match_score: string;
  match: Similar | null;
  shared_chapters: string[];
}

export interface DocumentOut {
  id: string;
  filename: string;
  size_bytes: number;
  status: string;
  error: string | null;
  pages: number | null;
  created_at: string;
  exam_slug: string;
  counts: Record<string, number>;
  questions: Extracted[] | null;
}

export interface Classification {
  id: string;
  chapter_id: string | null;
  chapter_name: string | null;
  suggestion: string | null;
  method: string;
  provider: string | null;
  model: string | null;
  confidence: string;
  rationale: string | null;
  decision: string;
  created_at: string;
}

export interface ReviewItem {
  question: QuestionDetail & { version?: number; exam_id?: string };
  classifications: Classification[];
  links: Similar[];
  priority: string;
}

export interface LinkOut {
  id: string;
  category: string;
  score: string;
  method: string;
  status: string;
  a: Similar;
  b: Similar;
}

export interface SourceAdmin {
  id: string;
  name: string;
  owner: string;
  url: string | null;
  licence: string | null;
  rights_status: string;
  attribution: string | null;
  expires_at: string | null;
  is_demo: boolean;
  evidence: string | null;
  questions: number;
}

export interface Complaint {
  id: string;
  complainant_name: string;
  complainant_email: string;
  content_url: string;
  question_id: string | null;
  description: string;
  status: string;
  respond_by: string;
  resolution: string | null;
  created_at: string;
}
