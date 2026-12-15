import { DemoDataLabel } from "@examverse/ui";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { LoadError } from "@/components/content-states";
import { PageContainer } from "@/components/layout";
import { RichText } from "@/components/question/rich-text";
import { TableRegion } from "@/components/table-region";
import { coverageLabel, supportLevelLabel } from "@/lib/labels";
import { titled } from "@/lib/page-title";
import { param, publicGet, publicPage, query, type Schemas } from "@/lib/server-api";

type Detail = Schemas["ExamDetailOut"];
type Paper = Schemas["PaperOut"];
type Params = {
  params: Promise<{ slug: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const date = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" });

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { slug } = await params;
  if (!SLUG.test(slug)) return { title: titled("Exam") };
  const res = await publicGet<Detail>(`/api/v1/exams/${slug}`);
  return { title: titled(res.ok ? res.data.name_en : "Exam") };
}

function CoverageCell({ paper }: { paper: Paper }) {
  const c = paper.coverage;
  if (!c) return <span className="text-muted">Not computed yet</span>;
  return (
    <span>
      {coverageLabel(c.status)}
      <span className="block text-sm text-muted">
        {c.questions_verified} verified
        {c.questions_expected ? ` of ${c.questions_expected}` : " (expected count not recorded)"}
      </span>
    </span>
  );
}

export default async function ExamPage({ params, searchParams }: Params) {
  const { slug } = await params;
  if (!SLUG.test(slug) || slug.length > 80) notFound();
  const cursor = param((await searchParams).cursor, 400);
  const [exam, papers] = await Promise.all([
    publicGet<Detail>(`/api/v1/exams/${slug}`),
    publicPage<Paper>(`/api/v1/exams/${slug}/papers${query({ cursor, limit: 50 })}`),
  ]);
  if (!exam.ok && exam.status === 404) notFound();
  if (!exam.ok)
    return (
      <PageContainer lang="en">
        <LoadError status={exam.status} requestId={exam.requestId} what="This exam" retryHref={`/exams/${slug}`} />
      </PageContainer>
    );
  const e = exam.data;
  const cov = e.coverage;
  return (
    <PageContainer lang="en">
      <nav aria-label="Breadcrumb" className="mb-4 text-sm">
        <Link href="/exams" className="text-primary underline underline-offset-4">
          Exams
        </Link>{" "}
        / <span aria-current="page">{e.short_name}</span>
      </nav>
      <header className="mb-6 flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold md:text-[32px]">{e.name_en}</h1>
          {e.is_demo ? <DemoDataLabel /> : null}
        </div>
        {e.name_hi ? (
          <p lang="hi" className="text-lg">
            {e.name_hi}
          </p>
        ) : null}
        <p className="text-muted-page">
          Conducted by {e.conducting_body} · {supportLevelLabel(e.support_level)} · Languages:{" "}
          {e.languages.map((l) => (l === "hi" ? "Hindi" : "English")).join(", ")}
        </p>
        {e.official_url ? (
          <a
            href={e.official_url}
            rel="noopener noreferrer"
            className="self-start text-primary underline underline-offset-4"
          >
            Official website
          </a>
        ) : null}
      </header>

      {e.description_md ? (
        <RichText source={e.description_md} className="mb-8 flex max-w-prose flex-col gap-3" />
      ) : null}

      <section aria-labelledby="questions" className="mb-8 flex flex-col gap-2 border-y border-border bg-content p-4">
        <h2 id="questions" className="text-xl font-semibold">
          Questions
        </h2>
        {e.published_questions > 0 ? (
          <>
            <p>{e.published_questions} verified questions with cleared rights are published.</p>
            <Link
              href={`/questions${query({ exam: e.slug })}`}
              className="inline-flex min-h-11 items-center self-start rounded-md bg-primary-solid px-4 font-medium text-on-primary hover:bg-primary-deep"
            >
              Browse questions
            </Link>
          </>
        ) : (
          <p>
            No questions are published for this exam yet. Questions appear only after their source and rights are
            verified.
          </p>
        )}
      </section>

      <section aria-labelledby="coverage" className="mb-8">
        <h2 id="coverage" className="mb-2 text-xl font-semibold">
          Coverage
        </h2>
        {cov.papers === 0 ? (
          <p>No papers are recorded for this exam yet.</p>
        ) : (
          <p>
            {cov.papers} papers recorded
            {Object.entries(cov.by_status).length > 0
              ? `: ${Object.entries(cov.by_status)
                  .map(([s, n]) => `${n} ${coverageLabel(s).toLowerCase()}`)
                  .join(", ")}`
              : ""}
            {cov.papers_not_computed > 0 ? `; ${cov.papers_not_computed} not computed yet` : ""}.
            {cov.last_updated ? ` Last updated ${date.format(new Date(cov.last_updated))}.` : ""}
          </p>
        )}
      </section>

      {e.patterns.length > 0 ? (
        <section aria-labelledby="pattern" className="mb-8 flex flex-col gap-4">
          <h2 id="pattern" className="text-xl font-semibold">
            Exam pattern
          </h2>
          {e.patterns.map((p) => (
            <div key={p.id} className="flex flex-col gap-2">
              <h3 className="font-semibold">
                {p.valid_from_year}
                {p.valid_to_year === p.valid_from_year ? "" : `–${p.valid_to_year ?? "present"}`}: {p.duration_minutes}{" "}
                minutes, {p.total_marks} marks
              </h3>
              {p.sections.length > 0 ? (
                <TableRegion label={`Sections from ${p.valid_from_year}`}>
                  <table className="w-full text-left text-sm tabular-nums">
                    <thead className="border-b border-border">
                      <tr>
                        <th scope="col" className="py-2 pr-4 font-medium">
                          Section
                        </th>
                        <th scope="col" className="py-2 pr-4 font-medium">
                          Questions
                        </th>
                        <th scope="col" className="py-2 pr-4 font-medium">
                          Marks
                        </th>
                        <th scope="col" className="py-2 font-medium">
                          Time limit
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {p.sections.map((s) => (
                        <tr key={s.code}>
                          <td className="py-2 pr-4">{s.name_en}</td>
                          <td className="py-2 pr-4">{s.question_count ?? "—"}</td>
                          <td className="py-2 pr-4">{s.marks ?? "—"}</td>
                          <td className="py-2">{s.time_limit_minutes ? `${s.time_limit_minutes} min` : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableRegion>
              ) : null}
              <p className="text-sm text-muted">Source: {p.source_reference}</p>
            </div>
          ))}
        </section>
      ) : null}

      <section aria-labelledby="papers">
        <h2 id="papers" className="mb-2 text-xl font-semibold">
          Papers
        </h2>
        {!papers.ok ? (
          <LoadError
            status={papers.status}
            requestId={papers.requestId}
            what="The paper list"
            retryHref={`/exams/${slug}`}
          />
        ) : papers.data.rows.length === 0 ? (
          <p>No papers are recorded for this exam yet.</p>
        ) : (
          <>
            <TableRegion label="Papers and coverage">
              <table className="w-full text-left text-sm tabular-nums">
                <caption className="sr-only">Papers, newest first, with verified coverage</caption>
                <thead className="border-b border-border">
                  <tr>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Year
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Paper
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Official key
                    </th>
                    <th scope="col" className="py-2 font-medium">
                      Coverage
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {papers.data.rows.map((p) => (
                    <tr key={p.id} className="align-top">
                      <td className="py-2 pr-4">{p.year}</td>
                      <td className="py-2 pr-4">
                        {p.paper_code}
                        {[p.shift, p.session, p.set_label].filter(Boolean).map((x) => ` · ${x}`)}
                        {p.is_demo ? (
                          <span className="ml-2">
                            <DemoDataLabel />
                          </span>
                        ) : null}
                      </td>
                      <td className="py-2 pr-4">
                        {p.official_key_status === "NONE"
                          ? "Not released"
                          : p.official_key_status === "FINAL"
                            ? "Final"
                            : "Provisional"}
                      </td>
                      <td className="py-2">
                        <CoverageCell paper={p} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableRegion>
            {papers.data.next ? (
              <Link
                href={`/exams/${slug}${query({ cursor: papers.data.next })}`}
                className="mt-4 inline-flex min-h-11 items-center rounded-md border border-primary px-4 font-medium text-primary hover:bg-soft"
              >
                More papers
              </Link>
            ) : null}
          </>
        )}
      </section>
    </PageContainer>
  );
}
