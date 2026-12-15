import { DemoDataLabel } from "@examverse/ui";
import type { Metadata } from "next";
import Link from "next/link";

import { EmptyState, LoadError } from "@/components/content-states";
import { FilterForm, FilterSubmit } from "@/components/filter-form";
import { PageContainer, PageTitle } from "@/components/layout";
import { supportLevelLabel } from "@/lib/labels";
import { titled } from "@/lib/page-title";
import { param, publicPage, query, type Schemas } from "@/lib/server-api";

export const metadata: Metadata = { title: titled("Exams") };

type Exam = Schemas["ExamOut"];

export default async function ExamsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const sp = await searchParams;
  const q = param(sp.q, 80);
  const cursor = param(sp.cursor, 400);
  const res = await publicPage<Exam>(`/api/v1/exams${query({ q, cursor, limit: 30 })}`);
  return (
    <PageContainer lang="en">
      <PageTitle lead="Exams with their official pattern and how much of each paper has verified questions. Counts come from verified records only.">
        Exams
      </PageTitle>
      <FilterForm label="Search exams" role="search" className="mb-6 flex flex-col gap-2 md:flex-row md:items-end">
        <label className="flex flex-col gap-1 md:flex-1">
          <span className="text-sm font-medium">Search by name or short name</span>
          <input
            name="q"
            defaultValue={q}
            maxLength={80}
            className="min-h-11 rounded-md border border-border-strong bg-content px-3 text-text"
          />
        </label>
        <FilterSubmit>Search</FilterSubmit>
      </FilterForm>
      {!res.ok ? (
        <LoadError status={res.status} requestId={res.requestId} what="The exam list" retryHref="/exams" />
      ) : res.data.rows.length === 0 ? (
        <EmptyState title={q ? `No exams match "${q}"` : "No exams are listed yet"}>
          {q ? (
            <Link href="/exams" className="text-primary underline underline-offset-4">
              Show all exams
            </Link>
          ) : (
            "Exams appear here once their official details have been checked."
          )}
        </EmptyState>
      ) : (
        <>
          <ul className="divide-y divide-border border-y border-border bg-content">
            {res.data.rows.map((e) => (
              <li key={e.id} className="flex flex-col gap-1 px-4 py-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href={`/exams/${e.slug}`}
                    className="text-lg font-semibold text-primary underline-offset-4 hover:underline"
                  >
                    {e.name_en}
                  </Link>
                  <span className="text-muted">({e.short_name})</span>
                  {e.is_demo ? <DemoDataLabel /> : null}
                </div>
                {e.name_hi ? <span lang="hi">{e.name_hi}</span> : null}
                <span className="text-sm text-muted">
                  {e.conducting_body} · {e.category.name_en} · {supportLevelLabel(e.support_level)}
                </span>
              </li>
            ))}
          </ul>
          {res.data.next ? (
            <Link
              href={`/exams${query({ q, cursor: res.data.next })}`}
              className="mt-4 inline-flex min-h-11 items-center rounded-md border border-primary px-4 font-medium text-primary hover:bg-soft"
            >
              Next page
            </Link>
          ) : null}
        </>
      )}
    </PageContainer>
  );
}
