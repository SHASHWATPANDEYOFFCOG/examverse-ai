"use client";

import { ArrowRight, Timer } from "lucide-react";
import Link from "next/link";
import { AccuracyTable } from "@/components/analytics";
import { Gate } from "@/components/gate";
import { Badge, ButtonLink, Container, Empty, ErrorNotice, Loading, PageHeader, Section, Stat, Table, Td, Th } from "@/components/ui";
import { dateTime, num, pct } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { AttemptRow, StudentAnalytics } from "@/lib/types";

export default function Page() {
  return (
    <Gate>
      <Dashboard />
    </Gate>
  );
}

function Dashboard() {
  const { user } = useSession();
  const a = useApi<StudentAnalytics>("/me/analytics", { auth: true, staleTime: 0 });
  const attempts = useApi<AttemptRow[]>("/me/attempts", { auth: true, staleTime: 0 });
  const live = (attempts.data ?? []).filter((x) => x.status === "IN_PROGRESS" && new Date(x.deadline) > new Date());
  const submitted = (a.data?.attempts ?? []).filter((x) => x.submitted_at);
  const avgAcc = submitted.length
    ? submitted.reduce((s, x) => s + (x.accuracy ?? 0), 0) / submitted.filter((x) => x.accuracy !== null).length || null
    : null;

  return (
    <>
      <PageHeader
        title={`Welcome back, ${user?.full_name.split(" ")[0] ?? ""}`}
        description="Your progress from submitted mock tests. Chapters need at least three attempted questions before they are called weak or strong."
        actions={
          <ButtonLink href="/mocks">
            <Timer className="size-4" aria-hidden /> New mock test
          </ButtonLink>
        }
      />
      <Container className="space-y-10">
        {live.map((x) => (
          <div key={x.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-accent bg-accent-soft/60 p-4">
            <div>
              <p className="font-semibold text-primary-deep">{x.title} is still running</p>
              <p className="text-sm text-muted">The server clock keeps going; it closes at {dateTime(x.deadline)}.</p>
            </div>
            <ButtonLink href={`/attempts/${x.id}`} variant="accent" size="sm">
              Resume <ArrowRight className="size-4" aria-hidden />
            </ButtonLink>
          </div>
        ))}
        {a.isLoading && <Loading rows={3} />}
        {a.error && <ErrorNotice error={a.error} retry={() => a.refetch()} />}
        {a.data && (
          <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Mocks submitted" value={submitted.length} />
              <Stat label="Questions attempted" value={a.data.questions_attempted} />
              <Stat label="Average accuracy" value={pct(avgAcc)} />
              <Stat label="Time per question" value={a.data.avg_seconds_per_question ? `${a.data.avg_seconds_per_question}s` : "—"} />
            </div>

            {submitted.length === 0 ? (
              <Empty title="No mock tests submitted yet">
                Build a mock from previous-year questions — by chapter, year or type — and your analytics will appear here.
                <div className="mt-4">
                  <ButtonLink href="/mocks" size="sm">
                    Build your first mock
                  </ButtonLink>
                </div>
              </Empty>
            ) : (
              <>
                <div className="grid gap-6 lg:grid-cols-2">
                  <Section title="Revise first" description="Chapters below 50% accuracy.">
                    {a.data.weak.length ? (
                      <ul className="divide-y divide-line rounded-lg border border-line bg-content">
                        {a.data.weak.map((c) => (
                          <li key={c.id} className="flex items-center justify-between gap-3 px-4 py-3">
                            <span className="font-medium">{c.name}</span>
                            <Badge tone="error">{pct(c.accuracy)} · {c.correct}/{c.attempted}</Badge>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <Empty title="No weak chapters yet" />
                    )}
                  </Section>
                  <Section title="Strong chapters" description="80% accuracy or better.">
                    {a.data.strong.length ? (
                      <ul className="divide-y divide-line rounded-lg border border-line bg-content">
                        {a.data.strong.map((c) => (
                          <li key={c.id} className="flex items-center justify-between gap-3 px-4 py-3">
                            <span className="font-medium">{c.name}</span>
                            <Badge tone="success">{pct(c.accuracy)} · {c.correct}/{c.attempted}</Badge>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <Empty title="Keep practising">Strong chapters appear after three or more questions at 80%+.</Empty>
                    )}
                  </Section>
                </div>

                <Section title="Chapter performance">
                  <AccuracyTable rows={a.data.chapters} label="Chapter" />
                </Section>

                <Section title="Score history">
                  <Table>
                    <thead>
                      <tr>
                        <Th>Mock</Th>
                        <Th className="hidden sm:table-cell">Submitted</Th>
                        <Th className="text-right">Score</Th>
                        <Th className="text-right">Accuracy</Th>
                        <Th />
                      </tr>
                    </thead>
                    <tbody>
                      {submitted.map((x) => (
                        <tr key={x.attempt_id}>
                          <Td className="font-medium">
                            {x.title}
                            <span className="block text-xs font-normal text-muted">{x.exam}</span>
                          </Td>
                          <Td className="hidden text-muted sm:table-cell">{dateTime(x.submitted_at)}</Td>
                          <Td className="text-right tabular-nums">
                            {num(x.score)} / {num(x.max_score)}
                          </Td>
                          <Td className="text-right tabular-nums">{pct(x.accuracy)}</Td>
                          <Td className="text-right">
                            <Link href={`/attempts/${x.attempt_id}/result`} className="text-sm font-medium text-primary hover:underline">
                              Review
                            </Link>
                          </Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </Section>
              </>
            )}
          </>
        )}
      </Container>
    </>
  );
}
