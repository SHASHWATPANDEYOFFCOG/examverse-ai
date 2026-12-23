"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Clock, ListChecks, Play } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Button, ButtonLink, Card, Container, Empty, ErrorNotice, Field, inputClass, Loading, PageHeader, Section } from "@/components/ui";
import { dateTime, qtypeLabel } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { AttemptState, ExamDetail, ExamSummary, MockOut } from "@/lib/types";
import { rememberDevice } from "@/lib/attempt-store";

export function Mocks() {
  const { status } = useSession();
  return (
    <>
      <PageHeader
        title="Mock tests"
        description="Build a timed test from previous-year questions. The clock runs on the server, answers save as you go, and the result breaks down by subject and chapter."
      />
      <Container className="grid gap-8 lg:grid-cols-[1.1fr_1fr]">
        {status === "anonymous" ? (
          <Card className="p-6">
            <h2 className="font-serif text-xl font-semibold text-primary-deep">Sign in to build a mock</h2>
            <p className="mt-2 text-muted">Mock tests are saved to your account so you can resume on another device and track progress.</p>
            <div className="mt-4 flex gap-2">
              <ButtonLink href="/login?next=/mocks">Sign in</ButtonLink>
              <ButtonLink href="/register" variant="secondary">
                Create account
              </ButtonLink>
            </div>
          </Card>
        ) : (
          <>
            <Builder />
            <MyMocks />
          </>
        )}
      </Container>
    </>
  );
}

function Builder() {
  const { api, status } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const exams = useApi<ExamSummary[]>("/exams");
  const available = (exams.data ?? []).filter((e) => e.published_questions > 0);
  const [chosenExam, setExamId] = useState(params.get("exam") ?? "");
  const examId = available.some((e) => e.id === chosenExam) ? chosenExam : (available[0]?.id ?? "");
  const slug = available.find((e) => e.id === examId)?.slug;
  const exam = useApi<ExamDetail>(slug ? `/exams/${slug}` : null);

  const [mode, setMode] = useState<"custom" | "paper">("custom");
  const [paperId, setPaperId] = useState("");
  const [chapters, setChapters] = useState<string[]>([]);
  const [qtypes, setQtypes] = useState<string[]>([]);
  const [yearFrom, setYearFrom] = useState("");
  const [yearTo, setYearTo] = useState("");
  const [repeatsOnly, setRepeatsOnly] = useState(false);
  const [count, setCount] = useState(10);
  const [minutes, setMinutes] = useState(20);
  const [negative, setNegative] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const papers = [...(exam.data?.paper_list ?? [])].filter((p) => p.published_questions > 0).sort((a, b) => b.year - a.year);
  const years = [...new Set(papers.map((p) => p.year))].sort();

  const create = async () => {
    setBusy(true);
    setError(null);
    try {
      const body =
        mode === "paper"
          ? { exam_id: examId, paper_id: paperId, count: 100, duration_minutes: minutes, negative_marking: negative }
          : {
              exam_id: examId,
              chapter_ids: chapters,
              qtypes,
              year_from: yearFrom ? Number(yearFrom) : null,
              year_to: yearTo ? Number(yearTo) : null,
              repeats_only: repeatsOnly,
              count,
              duration_minutes: minutes,
              negative_marking: negative,
            };
      const mock = await api<MockOut>("/mocks", { body, headers: { "Idempotency-Key": crypto.randomUUID() } });
      const att = await api<AttemptState>(`/mocks/${mock.id}/attempts`, { method: "POST" });
      if (att.device_token) rememberDevice(att.id, att.device_token);
      qc.invalidateQueries({ queryKey: ["/mocks"] });
      router.push(`/attempts/${att.id}`);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };

  if (status === "loading" || exams.isLoading) return <Loading rows={5} />;
  if (!available.length) return <Empty title="No exam has published questions yet" />;

  const toggle = (list: string[], set: (v: string[]) => void, v: string) =>
    set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

  return (
    <Section title="Build a mock">
      <Card className="space-y-5 p-5 sm:p-6">
        <Field label="Exam" htmlFor="exam">
          <select id="exam" value={examId} onChange={(e) => { setExamId(e.target.value); setChapters([]); setPaperId(""); }} className={inputClass}>
            {available.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
        </Field>

        <div role="radiogroup" aria-label="Mock type" className="grid grid-cols-2 gap-2">
          {(
            [
              ["custom", "Custom practice", "Pick chapters, years and types"],
              ["paper", "Full paper", "Reattempt a previous year's paper"],
            ] as const
          ).map(([k, label, hint]) => (
            <button
              key={k}
              role="radio"
              aria-checked={mode === k}
              onClick={() => setMode(k)}
              className={`rounded-md border p-3 text-left ${mode === k ? "border-primary bg-primary-soft/60" : "border-line hover:border-primary/50"}`}
            >
              <span className="block font-medium">{label}</span>
              <span className="text-xs text-muted">{hint}</span>
            </button>
          ))}
        </div>

        {mode === "paper" ? (
          <Field label="Paper" htmlFor="paper">
            <select id="paper" value={paperId} onChange={(e) => setPaperId(e.target.value)} className={inputClass}>
              <option value="">Choose a paper</option>
              {papers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title} — {p.published_questions} questions
                </option>
              ))}
            </select>
          </Field>
        ) : (
          <>
            <fieldset>
              <legend className="mb-2 text-sm font-medium">Chapters <span className="font-normal text-muted">(none selected = whole syllabus)</span></legend>
              <div className="max-h-64 space-y-3 overflow-y-auto rounded-md border border-line p-3">
                {(exam.data?.subjects ?? []).map((s) => (
                  <div key={s.id}>
                    <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-muted">{s.name}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {s.chapters.map((c) => {
                        const on = chapters.includes(c.id);
                        return (
                          <button
                            key={c.id}
                            type="button"
                            aria-pressed={on}
                            onClick={() => toggle(chapters, setChapters, c.id)}
                            className={`rounded-sm border px-2 py-1 text-sm ${on ? "border-primary bg-primary text-white" : "border-line bg-content hover:border-primary/60"}`}
                          >
                            {c.name}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend className="mb-2 text-sm font-medium">Question types</legend>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(qtypeLabel).map(([k, v]) => (
                  <button
                    key={k}
                    type="button"
                    aria-pressed={qtypes.includes(k)}
                    onClick={() => toggle(qtypes, setQtypes, k)}
                    className={`rounded-sm border px-2.5 py-1 text-sm ${qtypes.includes(k) ? "border-primary bg-primary text-white" : "border-line bg-content hover:border-primary/60"}`}
                  >
                    {v}
                  </button>
                ))}
              </div>
            </fieldset>
            <div className="grid grid-cols-2 gap-3">
              <Field label="From year" htmlFor="yf">
                <select id="yf" value={yearFrom} onChange={(e) => setYearFrom(e.target.value)} className={inputClass}>
                  <option value="">Earliest</option>
                  {years.map((y) => <option key={y}>{y}</option>)}
                </select>
              </Field>
              <Field label="To year" htmlFor="yt">
                <select id="yt" value={yearTo} onChange={(e) => setYearTo(e.target.value)} className={inputClass}>
                  <option value="">Latest</option>
                  {years.map((y) => <option key={y}>{y}</option>)}
                </select>
              </Field>
            </div>
            <label className="flex items-start gap-3 text-sm">
              <input type="checkbox" checked={repeatsOnly} onChange={(e) => setRepeatsOnly(e.target.checked)} className="mt-1 size-4 accent-[#17365D]" />
              <span>
                <span className="font-medium">Only questions that were asked again</span>
                <span className="block text-muted">Confirmed exact and near repeats across years.</span>
              </span>
            </label>
            <Field label={`Questions: ${count}`} htmlFor="count">
              <input id="count" type="range" min={1} max={50} value={count} onChange={(e) => setCount(Number(e.target.value))} className="w-full accent-[#17365D]" />
            </Field>
          </>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Duration (minutes)" htmlFor="mins">
            <input id="mins" type="number" min={1} max={300} value={minutes} onChange={(e) => setMinutes(Math.max(1, Math.min(300, Number(e.target.value) || 1)))} className={inputClass} />
          </Field>
          <label className="flex items-end gap-2 pb-2 text-sm">
            <input type="checkbox" checked={negative} onChange={(e) => setNegative(e.target.checked)} className="size-4 accent-[#17365D]" />
            Negative marking
          </label>
        </div>
        {error ? <ErrorNotice error={error} /> : null}
        <Button onClick={create} busy={busy} disabled={!examId || (mode === "paper" && !paperId)} size="lg" className="w-full">
          <Play className="size-4" aria-hidden /> Start the test
        </Button>
        <p className="text-xs text-muted">The timer starts on the server as soon as you press start.</p>
      </Card>
    </Section>
  );
}

function MyMocks() {
  const { api } = useSession();
  const router = useRouter();
  const mocks = useApi<MockOut[]>("/mocks", { auth: true, staleTime: 0 });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  const start = async (m: MockOut) => {
    if (m.live_attempt_id) {
      router.push(`/attempts/${m.live_attempt_id}`);
      return;
    }
    setBusy(m.id);
    setError(null);
    try {
      const att = await api<AttemptState>(`/mocks/${m.id}/attempts`, { method: "POST" });
      if (att.device_token) rememberDevice(att.id, att.device_token);
      router.push(`/attempts/${att.id}`);
    } catch (e) {
      setError(e);
      setBusy(null);
    }
  };

  return (
    <Section title="Your mocks">
      {mocks.isLoading && <Loading rows={3} />}
      {mocks.error && <ErrorNotice error={mocks.error} />}
      {error ? <ErrorNotice error={error} /> : null}
      {mocks.data?.length === 0 && <Empty title="No mocks yet">Mocks you build appear here, ready to reattempt.</Empty>}
      <ul className="space-y-2">
        {mocks.data?.map((m) => (
          <li key={m.id} className="rounded-lg border border-line bg-content p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-semibold text-primary-deep">{m.title}</p>
                <p className="mt-0.5 flex flex-wrap gap-x-3 text-sm text-muted">
                  <span className="inline-flex items-center gap-1"><ListChecks className="size-3.5" aria-hidden /> {m.question_count} questions</span>
                  <span className="inline-flex items-center gap-1"><Clock className="size-3.5" aria-hidden /> {Math.round(m.duration_seconds / 60)} min</span>
                  <span>{m.attempts} attempt{m.attempts === 1 ? "" : "s"}</span>
                  <span>{dateTime(m.created_at)}</span>
                </p>
              </div>
              <Button size="sm" variant={m.live_attempt_id ? "accent" : "secondary"} onClick={() => start(m)} busy={busy === m.id}>
                {m.live_attempt_id ? "Resume" : m.attempts ? "Reattempt" : "Start"} <ArrowRight className="size-4" aria-hidden />
              </Button>
            </div>
          </li>
        ))}
      </ul>
      {(mocks.data?.length ?? 0) > 0 && (
        <p className="text-sm text-muted">
          Past results are on your <Link href="/dashboard" className="font-medium text-primary hover:underline">dashboard</Link>.
        </p>
      )}
    </Section>
  );
}
