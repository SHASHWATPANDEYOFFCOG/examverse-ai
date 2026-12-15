import type { Metadata } from "next";
import Link from "next/link";

import { EmptyState, LoadError } from "@/components/content-states";
import { FilterForm, FilterSubmit } from "@/components/filter-form";
import { PageContainer, PageTitle } from "@/components/layout";
import { type PublicQuestion, QuestionView } from "@/components/question/question-view";
import { originLabel, questionTypeLabel } from "@/lib/labels";
import { titled } from "@/lib/page-title";
import { param, publicPage, query } from "@/lib/server-api";

export const metadata: Metadata = { title: titled("Question bank") };

const TYPES = [
  "MCQ",
  "MSQ",
  "NAT",
  "ASSERTION_REASON",
  "MATCH",
  "MATRIX_MATCH",
  "FILL_BLANK",
  "TRUE_FALSE",
  "DESCRIPTIVE",
  "CODING",
  "PASSAGE_SET_ITEM",
  "CASE_STUDY_ITEM",
];
const ORIGINS = ["OFFICIAL_PYQ", "LICENSED", "EXPERT_VERIFIED", "AI_GENERATED"];
const SLUG = /^[a-z0-9-]{1,80}$/;
const YEAR = /^(19[5-9]\d|20\d\d|2100)$/;

const select = "min-h-11 rounded-md border border-border-strong bg-content px-3 text-text";

export default async function QuestionBankPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const sp = await searchParams;
  // Only allow-listed values reach the API; anything else is dropped rather than echoed.
  const examParam = param(sp.exam, 80);
  const exam = examParam && SLUG.test(examParam) ? examParam : undefined;
  const typeParam = param(sp.question_type, 30);
  const type = typeParam && TYPES.includes(typeParam) ? typeParam : undefined;
  const originParam = param(sp.origin, 30);
  const origin = originParam && ORIGINS.includes(originParam) ? originParam : undefined;
  const fromParam = param(sp.year_gte, 4);
  const toParam = param(sp.year_lte, 4);
  const yearFrom = fromParam && YEAR.test(fromParam) ? fromParam : undefined;
  const yearTo = toParam && YEAR.test(toParam) ? toParam : undefined;
  const cursor = param(sp.cursor, 400);
  const filters = { exam, question_type: type, origin, year_gte: yearFrom, year_lte: yearTo };
  const res = await publicPage<PublicQuestion>(`/api/v1/questions${query({ ...filters, cursor, limit: 10 })}`);
  const filtered = Object.values(filters).some(Boolean);

  return (
    <PageContainer lang="en">
      <PageTitle lead="Published questions whose source and rights are verified. Every question shows where it comes from.">
        Question bank
      </PageTitle>
      <FilterForm label="Filter questions" className="mb-6 grid gap-3 md:grid-cols-3 lg:grid-cols-6 lg:items-end">
        {exam ? <input type="hidden" name="exam" value={exam} /> : null}
        <label className="flex flex-col gap-1 lg:col-span-2">
          <span className="text-sm font-medium">Question type</span>
          <select name="question_type" defaultValue={type ?? ""} className={select}>
            <option value="">Any type</option>
            {TYPES.map((t) => (
              <option key={t} value={t}>
                {questionTypeLabel(t)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-medium">Origin</span>
          <select name="origin" defaultValue={origin ?? ""} className={select}>
            <option value="">Any origin</option>
            {ORIGINS.map((o) => (
              <option key={o} value={o}>
                {originLabel(o)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-medium">From year</span>
          <input
            name="year_gte"
            inputMode="numeric"
            pattern="\d{4}"
            maxLength={4}
            defaultValue={yearFrom}
            className={select}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-medium">To year</span>
          <input
            name="year_lte"
            inputMode="numeric"
            pattern="\d{4}"
            maxLength={4}
            defaultValue={yearTo}
            className={select}
          />
        </label>
        <FilterSubmit>Apply filters</FilterSubmit>
      </FilterForm>
      {exam ? (
        <p className="mb-4 text-sm">
          Showing questions for{" "}
          <Link href={`/exams/${exam}`} className="text-primary underline underline-offset-4">
            {exam}
          </Link>{" "}
          ·{" "}
          <Link href="/questions" className="text-primary underline underline-offset-4">
            All exams
          </Link>
        </p>
      ) : null}
      {!res.ok ? (
        <LoadError status={res.status} requestId={res.requestId} what="The question bank" retryHref="/questions" />
      ) : res.data.rows.length === 0 ? (
        <EmptyState title={filtered ? "No published questions match these filters" : "No questions are published yet"}>
          {filtered ? (
            <Link href="/questions" className="text-primary underline underline-offset-4">
              Clear filters
            </Link>
          ) : (
            "Questions are published only after their source and rights are verified and a reviewer has approved them."
          )}
        </EmptyState>
      ) : (
        <>
          <ol className="flex flex-col gap-6" aria-label="Questions">
            {res.data.rows.map((q) => (
              <li key={q.id} className="flex flex-col gap-2">
                <QuestionView question={q} />
                <Link
                  href={`/questions/${q.id}`}
                  className="inline-flex min-h-11 items-center self-start rounded-md border border-primary px-4 font-medium text-primary hover:bg-soft"
                >
                  Practise this question
                </Link>
              </li>
            ))}
          </ol>
          {res.data.next ? (
            <Link
              href={`/questions${query({ ...filters, cursor: res.data.next })}`}
              className="mt-6 inline-flex min-h-11 items-center rounded-md bg-primary-solid px-4 font-medium text-on-primary hover:bg-primary-deep"
            >
              Next page
            </Link>
          ) : null}
        </>
      )}
    </PageContainer>
  );
}
