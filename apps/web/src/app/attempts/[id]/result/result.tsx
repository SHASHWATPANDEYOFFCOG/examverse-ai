"use client";

import { Check, Minus, X } from "lucide-react";
import { useState } from "react";
import { AccuracyTable } from "@/components/analytics";
import { Gate } from "@/components/gate";
import { AnswerInput, SolutionView } from "@/components/question";
import { Badge, ButtonLink, Container, cx, ErrorNotice, Loading, Notice, PageHeader, Section, Stat } from "@/components/ui";
import { answerText, dateTime, duration, num, pct, qtypeLabel, specText } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { ResultOut } from "@/lib/types";

export function Result({ id }: { id: string }) {
  return (
    <Gate>
      <ResultView id={id} />
    </Gate>
  );
}

const filters = [
  ["all", "All"],
  ["incorrect", "Incorrect"],
  ["unattempted", "Unattempted"],
  ["correct", "Correct"],
] as const;

function ResultView({ id }: { id: string }) {
  const r = useApi<ResultOut>(`/attempts/${id}/result`, { auth: true });
  const [filter, setFilter] = useState<(typeof filters)[number][0]>("all");

  if (r.isLoading) return <Container><Loading rows={5} /></Container>;
  if (r.error || !r.data) return <Container><ErrorNotice error={r.error ?? new Error("Result not found")} /></Container>;
  const d = r.data;
  const shown = d.questions.filter((q) => filter === "all" || q.status === filter);

  return (
    <>
      <PageHeader
        eyebrow={<span>Submitted {dateTime(d.submitted_at)}{d.auto_submitted ? " · submitted automatically when time ran out" : ""}</span>}
        title={d.title}
        actions={
          <>
            <ButtonLink href="/mocks" variant="secondary">Reattempt or build another</ButtonLink>
            <ButtonLink href="/dashboard">Dashboard</ButtonLink>
          </>
        }
      />
      <Container className="space-y-10">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-lg border border-primary bg-primary p-4 text-white sm:col-span-2 lg:col-span-1">
            <p className="text-sm text-white/80">Score</p>
            <p className="mt-1 font-serif text-3xl font-semibold tabular-nums">
              {num(d.score)}<span className="text-lg text-white/70"> / {num(d.max_score)}</span>
            </p>
            {Number(d.negative) > 0 && <p className="mt-1 text-xs text-white/75">includes −{num(d.negative)} negative marks</p>}
          </div>
          <Stat label="Accuracy" value={pct(d.accuracy)} note="of attempted questions" />
          <Stat label="Correct" value={d.correct} />
          <Stat label="Incorrect" value={d.incorrect} />
          <Stat label="Time used" value={duration(d.time_spent_ms)} note={`${d.unattempted} unattempted`} />
        </div>

        {d.revise.length > 0 && (
          <Notice tone="warning" title="Revise these chapters next">
            {d.revise.join(" · ")}
          </Notice>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <Section title="By subject"><AccuracyTable rows={d.subjects} label="Subject" /></Section>
          <Section title="By chapter"><AccuracyTable rows={d.chapters} label="Chapter" /></Section>
        </div>

        <Section
          title="Question review"
          action={
            <div role="tablist" aria-label="Filter questions" className="flex flex-wrap gap-1 rounded-md border border-line bg-content p-1">
              {filters.map(([k, label]) => {
                const n = k === "all" ? d.questions.length : d.questions.filter((q) => q.status === k).length;
                return (
                  <button
                    key={k}
                    role="tab"
                    aria-selected={filter === k}
                    onClick={() => setFilter(k)}
                    className={cx("rounded-sm px-3 py-1.5 text-sm", filter === k ? "bg-primary text-white" : "hover:bg-soft")}
                  >
                    {label} <span className="tabular-nums opacity-75">{n}</span>
                  </button>
                );
              })}
            </div>
          }
        >
          <ol className="space-y-4">
            {shown.map((q) => (
              <li key={q.position} className="rounded-lg border border-line bg-content">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-4 py-3 text-sm sm:px-6">
                  <span className="font-semibold text-primary-deep">Q{q.position}</span>
                  <StatusBadge status={q.status} />
                  <span className="tabular-nums text-muted">{Number(q.marks) > 0 ? "+" : ""}{num(q.marks)} marks</span>
                  <span className="text-muted">{qtypeLabel[q.question.qtype]}</span>
                  {q.question.chapters.map((c) => <Badge key={c}>{c}</Badge>)}
                  <span className="ml-auto text-xs text-muted">{duration(q.time_spent_ms)}</span>
                </div>
                <div className="space-y-4 px-4 py-5 sm:px-6">
                  {q.question.answer_spec ? (
                    <>
                      <p className="prose-q">{q.question.stem}</p>
                      <AnswerInput
                        qid={`r-${q.position}`}
                        qtype={q.question.qtype}
                        options={q.question.options}
                        value={q.answer}
                        onChange={() => undefined}
                        disabled
                        reveal={q.question.answer_spec}
                      />
                      <p className="text-sm">
                        Your answer: <strong>{answerText(q.answer)}</strong> · Correct answer: <strong>{specText(q.question.answer_spec)}</strong>
                      </p>
                      {q.question.solutions.map((s) => <SolutionView key={s.id} s={s} />)}
                    </>
                  ) : (
                    <p className="text-sm text-muted">This question has been withdrawn from the bank. Your score for it is kept.</p>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </Section>
      </Container>
    </>
  );
}

function StatusBadge({ status }: { status: string }) {
  if (status === "correct") return <Badge tone="success"><Check className="size-3" aria-hidden /> Correct</Badge>;
  if (status === "incorrect") return <Badge tone="error"><X className="size-3" aria-hidden /> Incorrect</Badge>;
  return <Badge><Minus className="size-3" aria-hidden /> Unattempted</Badge>;
}
