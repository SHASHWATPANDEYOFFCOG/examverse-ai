"use client";

import { ArrowRight, FileSearch, Layers, Repeat2, Search, ShieldCheck, Timer } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ChapterFrequencyTable, RepetitionSummary } from "@/components/analytics";
import { Badge, ButtonLink, CoverageBadge, DemoBadge, inputClass, Skeleton } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { ExamAnalytics, ExamDetail, ExamSummary } from "@/lib/types";

const FEATURED = "gate-cse";

export function Home() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const exams = useApi<ExamSummary[]>("/exams");
  const featured = useApi<ExamDetail>(`/exams/${FEATURED}`);
  const analytics = useApi<ExamAnalytics>(`/exams/${FEATURED}/analytics`);

  const categories = new Map<string, ExamSummary[]>();
  for (const e of exams.data ?? []) categories.set(e.category, [...(categories.get(e.category) ?? []), e]);
  const totals = (exams.data ?? []).reduce(
    (a, e) => ({ questions: a.questions + e.published_questions, papers: a.papers + e.papers }),
    { questions: 0, papers: 0 },
  );
  const confirmed = analytics.data
    ? (analytics.data.repetition.EXACT ?? 0) + (analytics.data.repetition.NEAR ?? 0)
    : null;

  return (
    <>
      {/* Hero: search on the left, a real paper explorer on the right. */}
      <section className="border-b border-line bg-content">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:py-16">
          <div className="flex flex-col justify-center">
            <p className="text-sm font-medium uppercase tracking-[0.14em] text-accent-ink">Previous-year questions · mocks · analytics</p>
            <h1 className="mt-3 font-serif text-4xl font-bold leading-tight text-primary-deep sm:text-5xl">
              Prepare from what the examiners actually asked.
            </h1>
            <p className="measure mt-4 text-lg text-muted">
              A rights-cleared question bank where repeated questions are detected and confirmed by reviewers, mock
              tests are timed by the server, and every chart tells you how complete its data is.
            </p>
            <form
              role="search"
              className="mt-7 flex max-w-lg gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                router.push(`/exams${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`);
              }}
            >
              <label htmlFor="exam-search" className="sr-only">
                Search exams
              </label>
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
                <input
                  id="exam-search"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="Search an exam — GATE, JEE, NEET…"
                  className={`${inputClass} h-12 pl-9`}
                />
              </div>
              <button className="h-12 rounded-md bg-primary px-5 font-medium text-white hover:bg-primary-deep">Search</button>
            </form>
            <dl className="mt-8 grid max-w-lg grid-cols-3 gap-4 border-t border-line pt-5">
              <HeroStat label="Published questions" value={exams.data ? totals.questions : null} />
              <HeroStat label="Papers tracked" value={exams.data ? totals.papers : null} />
              <HeroStat label="Confirmed repeats" value={confirmed} />
            </dl>
          </div>

          <div className="self-center rounded-lg border border-line bg-page/60 p-4 sm:p-5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-muted">Paper explorer</p>
                <h2 className="font-serif text-lg font-semibold text-primary-deep">{featured.data?.name ?? "GATE Computer Science"}</h2>
              </div>
              {featured.data?.is_demo && <DemoBadge />}
            </div>
            <div className="mt-4 overflow-hidden rounded-md border border-line bg-content">
              <table className="w-full text-sm">
                <caption className="sr-only">Paper availability by year</caption>
                <thead>
                  <tr className="bg-soft/60 text-left text-xs text-muted">
                    <th scope="col" className="px-3 py-2 font-semibold">Year</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Questions</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {featured.data
                    ? [...featured.data.paper_list]
                        .sort((a, b) => b.year - a.year)
                        .map((p) => (
                          <tr key={p.id} className="border-t border-line/70">
                            <td className="px-3 py-2.5 font-medium tabular-nums">{p.year}</td>
                            <td className="px-3 py-2.5 tabular-nums">
                              {p.published_questions}
                              <span className="text-muted"> / {p.expected_questions}</span>
                            </td>
                            <td className="px-3 py-2.5">
                              <CoverageBadge status={p.coverage} />
                            </td>
                          </tr>
                        ))
                    : Array.from({ length: 4 }, (_, i) => (
                        <tr key={i} className="border-t border-line/70">
                          <td colSpan={3} className="px-3 py-2.5">
                            <Skeleton className="h-5 w-full" />
                          </td>
                        </tr>
                      ))}
                </tbody>
              </table>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <ButtonLink href={`/exams/${FEATURED}/questions`} size="sm">
                Browse questions <ArrowRight className="size-4" aria-hidden />
              </ButtonLink>
              <ButtonLink href={`/exams/${FEATURED}`} size="sm" variant="secondary">
                Syllabus &amp; analytics
              </ButtonLink>
            </div>
          </div>
        </div>
      </section>

      {/* Exam categories from the catalogue. */}
      <section className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="font-serif text-2xl font-semibold text-primary-deep">Examinations</h2>
            <p className="mt-1 text-muted">Coverage grows as papers are cleared for publication; empty exams say so plainly.</p>
          </div>
          <Link href="/exams" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
            All exams
          </Link>
        </div>
        <div className="mt-6 grid gap-6 md:grid-cols-3">
          {exams.isLoading &&
            Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-40" />)}
          {[...categories.entries()].map(([cat, list]) => (
            <div key={cat}>
              <h3 className="mb-2 border-b-2 border-accent pb-1.5 text-sm font-semibold uppercase tracking-wider text-muted">{cat}</h3>
              <ul className="space-y-2">
                {list.map((e) => (
                  <li key={e.id}>
                    <Link
                      href={`/exams/${e.slug}`}
                      className="group block rounded-md border border-line bg-content p-4 transition-colors hover:border-primary"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-semibold text-primary-deep group-hover:underline">{e.name}</span>
                        {e.is_demo && <DemoBadge />}
                      </div>
                      <p className="mt-1 text-sm text-muted">{e.conducting_body}</p>
                      <p className="mt-2 text-sm tabular-nums">
                        {e.published_questions > 0 ? (
                          <>
                            <strong>{e.published_questions}</strong> questions · {e.papers} papers
                          </>
                        ) : (
                          <span className="text-muted">No papers cleared for publication yet</span>
                        )}
                      </p>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      {/* Repetition detection and chapter analytics, from live data. */}
      <section className="border-y border-line bg-content">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 lg:grid-cols-[1fr_1.2fr]">
          <div>
            <Badge tone="primary">
              <Repeat2 className="size-3" aria-hidden /> AI question analysis
            </Badge>
            <h2 className="mt-3 font-serif text-2xl font-semibold text-primary-deep">Which questions come back, and how</h2>
            <p className="measure mt-2 text-muted">
              Each new question is fingerprinted and compared with every earlier paper in three layers. A model may
              suggest a chapter when the rules are unsure, but nothing is published until a reviewer confirms it.
            </p>
            <div className="mt-6">
              {analytics.data ? <RepetitionSummary counts={analytics.data.repetition} /> : <Skeleton className="h-28" />}
            </div>
          </div>
          <div>
            <div className="mb-3 flex items-end justify-between">
              <h3 className="font-semibold text-ink">Most-asked chapters · {featured.data?.name ?? "GATE CSE"}</h3>
              <Link href={`/exams/${FEATURED}#analytics`} className="text-sm font-medium text-primary hover:underline">
                Full analytics
              </Link>
            </div>
            {analytics.data ? <ChapterFrequencyTable rows={analytics.data.chapters} limit={6} /> : <Skeleton className="h-72" />}
          </div>
        </div>
      </section>

      {/* What students do here. */}
      <section className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="grid gap-px overflow-hidden rounded-lg border border-line bg-line md:grid-cols-2 lg:grid-cols-4">
          <Feature icon={<Timer />} title="Server-timed mocks" href="/mocks">
            The deadline lives on the server. Answers autosave with version checks, survive reconnects, and can move to
            another device.
          </Feature>
          <Feature icon={<FileSearch />} title="Analyse your own paper" href="/uploads">
            Upload a PDF you own. Its questions are matched against the bank privately and can become a personal mock.
          </Feature>
          <Feature icon={<Layers />} title="Chapter-wise practice" href={`/exams/${FEATURED}/questions`}>
            Filter by subject, chapter, year and type. Check an answer, then read the verified solution.
          </Feature>
          <Feature icon={<ShieldCheck />} title="Rights first" href="/copyright">
            Every public question has a source with verified rights. Withdrawn permission removes it everywhere.
          </Feature>
        </div>
      </section>
    </>
  );
}

function HeroStat({ label, value }: { label: string; value: number | null }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 font-serif text-2xl font-semibold tabular-nums text-primary-deep">
        {value === null ? <Skeleton className="mt-1 h-7 w-12" /> : value}
      </dd>
    </div>
  );
}

function Feature({ icon, title, href, children }: { icon: React.ReactNode; title: string; href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className="group bg-content p-5 transition-colors hover:bg-primary-soft/50">
      <span className="grid size-9 place-items-center rounded-md bg-primary-soft text-primary [&>svg]:size-5" aria-hidden>
        {icon}
      </span>
      <h3 className="mt-3 font-semibold text-primary-deep group-hover:underline">{title}</h3>
      <p className="mt-1 text-sm text-muted">{children}</p>
    </Link>
  );
}
