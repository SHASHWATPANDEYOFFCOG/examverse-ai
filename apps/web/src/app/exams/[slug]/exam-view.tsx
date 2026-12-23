"use client";

import { ArrowRight, BookOpen, ChevronRight, Clock, Timer } from "lucide-react";
import Link from "next/link";
import {
  ChapterFrequencyTable,
  CompletenessNote,
  Distribution,
  RepetitionSummary,
  YearSubjectHeatmap,
} from "@/components/analytics";
import {
  ButtonLink,
  Container,
  CoverageBadge,
  DemoBadge,
  Empty,
  ErrorNotice,
  Loading,
  PageHeader,
  Section,
  Table,
  Td,
  Th,
} from "@/components/ui";
import { qtypeLabel } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { ExamAnalytics, ExamDetail } from "@/lib/types";

export function ExamView({ slug }: { slug: string }) {
  const exam = useApi<ExamDetail>(`/exams/${slug}`);
  const analytics = useApi<ExamAnalytics>(`/exams/${slug}/analytics`);

  if (exam.isLoading) {
    return (
      <Container>
        <Loading rows={5} />
      </Container>
    );
  }
  if (exam.error || !exam.data) {
    return (
      <Container>
        <ErrorNotice error={exam.error ?? new Error("Exam not found")} />
      </Container>
    );
  }
  const e = exam.data;
  const papers = [...e.paper_list].sort((a, b) => b.year - a.year);
  const a = analytics.data;

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <Link href="/exams" className="hover:text-primary hover:underline">
              Exams
            </Link>
            <ChevronRight className="size-3.5" aria-hidden />
            <span>{e.category}</span>
            {e.is_demo && <DemoBadge />}
          </>
        }
        title={e.name}
        description={e.description}
        actions={
          e.published_questions > 0 ? (
            <>
              <ButtonLink href={`/exams/${slug}/questions`}>
                <BookOpen className="size-4" aria-hidden /> Practise questions
              </ButtonLink>
              <ButtonLink href={`/mocks?exam=${e.id}`} variant="secondary">
                <Timer className="size-4" aria-hidden /> Build a mock
              </ButtonLink>
            </>
          ) : undefined
        }
      />
      <Container className="space-y-12">
        <div className="grid gap-4 sm:grid-cols-3">
          <InfoPanel label="Conducting body">{e.conducting_body}</InfoPanel>
          <InfoPanel label="Duration">
            <span className="inline-flex items-center gap-1.5">
              <Clock className="size-4 text-muted" aria-hidden /> {e.duration_minutes} minutes
            </span>
          </InfoPanel>
          <InfoPanel label="Published on ExamVerse">
            {e.published_questions} questions from {e.papers} papers
          </InfoPanel>
        </div>

        {Object.keys(e.marking).length > 0 && (
          <Section title="Marking scheme">
            <dl className="grid gap-3 md:grid-cols-3">
              {Object.entries(e.marking).map(([k, v]) => (
                <div key={k} className="rounded-lg border border-line bg-content p-4">
                  <dt className="text-sm font-semibold text-primary-deep">{qtypeLabel[k] ?? k}</dt>
                  <dd className="mt-1 text-sm text-muted">{v}</dd>
                </div>
              ))}
            </dl>
          </Section>
        )}

        <Section title="Paper availability" description="Questions are published paper by paper once their rights are cleared and each one is reviewed.">
          {papers.length === 0 ? (
            <Empty title="No papers yet">Papers for this exam have not been cleared for publication.</Empty>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Year</Th>
                  <Th>Paper</Th>
                  <Th className="text-right">Published</Th>
                  <Th>Status</Th>
                  <Th className="hidden sm:table-cell" />
                </tr>
              </thead>
              <tbody>
                {papers.map((p) => (
                  <tr key={p.id}>
                    <Td className="font-semibold tabular-nums">{p.year}</Td>
                    <Td>
                      {p.title}
                      {p.session && <span className="block text-xs text-muted">{p.session}</span>}
                    </Td>
                    <Td className="text-right tabular-nums">
                      {p.published_questions} <span className="text-muted">/ {p.expected_questions}</span>
                    </Td>
                    <Td>
                      <CoverageBadge status={p.coverage} />
                    </Td>
                    <Td className="hidden text-right sm:table-cell">
                      {p.published_questions > 0 && (
                        <Link href={`/exams/${slug}/questions?year=${p.year}`} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
                          Questions <ArrowRight className="size-3.5" aria-hidden />
                        </Link>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Section>

        <Section title="Syllabus" description="Subjects and chapters used for classification and chapter-wise practice.">
          {e.subjects.length === 0 ? (
            <Empty title="Syllabus not published yet" />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {e.subjects.map((s) => (
                <details key={s.id} className="group rounded-lg border border-line bg-content open:border-primary/40" open>
                  <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 font-semibold text-primary-deep">
                    {s.name}
                    <span className="text-xs font-normal text-muted">{s.chapters.length} chapter{s.chapters.length === 1 ? "" : "s"}</span>
                  </summary>
                  <ul className="border-t border-line px-4 py-2 text-sm">
                    {s.chapters.map((c) => (
                      <li key={c.id}>
                        <Link
                          href={`/exams/${slug}/questions?subject=${s.id}&chapter=${c.id}`}
                          className="flex items-center justify-between py-1.5 hover:text-primary hover:underline"
                        >
                          {c.name}
                          <ChevronRight className="size-3.5 text-muted" aria-hidden />
                        </Link>
                      </li>
                    ))}
                  </ul>
                </details>
              ))}
            </div>
          )}
        </Section>

        <div id="analytics" className="scroll-mt-28 space-y-8">
          <Section title="Paper analytics" description="Computed from published, reviewer-verified questions only.">
            {analytics.isLoading && <Loading rows={3} />}
            {analytics.error && <ErrorNotice error={analytics.error} />}
            {a && (
              <div className="space-y-8">
                <CompletenessNote c={a.completeness} />
                {a.completeness.questions === 0 ? (
                  <Empty title="No verified questions yet">Analytics appear once questions for this exam are published.</Empty>
                ) : (
                  <>
                    <div className="space-y-3">
                      <h3 className="font-semibold">Repetition across years</h3>
                      <RepetitionSummary counts={a.repetition} />
                    </div>
                    <div className="space-y-3">
                      <h3 className="font-semibold">Chapter frequency</h3>
                      <ChapterFrequencyTable rows={a.chapters} />
                    </div>
                    <div className="space-y-3">
                      <h3 className="font-semibold">Subject weight by year</h3>
                      <YearSubjectHeatmap data={a.year_subject} />
                    </div>
                    <div className="grid gap-4 md:grid-cols-3">
                      <Distribution title="Question types" data={a.types} labels={qtypeLabel} />
                      <Distribution title="Difficulty (reviewer-rated)" data={a.difficulty} />
                      <div className="rounded-lg border border-line bg-content p-4">
                        <h3 className="text-sm font-semibold">Most repeated chapters</h3>
                        <ol className="mt-3 space-y-2 text-sm">
                          {a.most_repeated_chapters.slice(0, 6).map((c, i) => (
                            <li key={c.chapter} className="flex justify-between gap-2">
                              <span>
                                <span className="mr-2 text-muted tabular-nums">{i + 1}.</span>
                                {c.chapter}
                              </span>
                              <span className="tabular-nums text-muted">{c.links} links</span>
                            </li>
                          ))}
                        </ol>
                      </div>
                    </div>
                    <div className="space-y-3">
                      <h3 className="font-semibold">Questions and marks per year</h3>
                      <Table>
                        <thead>
                          <tr>
                            <Th>Year</Th>
                            <Th className="text-right">Questions</Th>
                            <Th className="text-right">Marks</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {a.per_year.map((y) => (
                            <tr key={y.year}>
                              <Td className="tabular-nums">{y.year}</Td>
                              <Td className="text-right tabular-nums">{y.questions}</Td>
                              <Td className="text-right tabular-nums">{y.marks}</Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  </>
                )}
              </div>
            )}
          </Section>
        </div>
      </Container>
    </>
  );
}

function InfoPanel({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-content p-4">
      <p className="text-xs font-medium uppercase tracking-wider text-muted">{label}</p>
      <p className="mt-1 font-medium">{children}</p>
    </div>
  );
}
