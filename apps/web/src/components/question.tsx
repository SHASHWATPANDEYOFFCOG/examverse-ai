"use client";

import { Bookmark, BookmarkCheck, Check, Repeat2, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { ApiError } from "@/lib/api";
import { num, originLabel, qtypeLabel, specText } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { Answer, AnswerSpec, CheckResult, Option, QType, QuestionCard, Similar, Solution } from "@/lib/types";
import { repetitionInfo } from "./analytics";
import { Badge, Button, cx, DemoBadge, ErrorNotice, inputClass } from "./ui";

/** Exam, year, type and marks: the line above every question. */
export function QuestionMeta({ q }: { q: QuestionCard }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-muted">
      {q.year && (
        <span className="font-medium text-ink">
          {q.paper_title ?? q.year}
          {q.number ? ` · Q${q.number}` : ""}
        </span>
      )}
      <span>{qtypeLabel[q.qtype] ?? q.qtype}</span>
      <span className="tabular-nums">
        +{num(q.marks)}
        {Number(q.negative_marks) > 0 && <> / −{num(q.negative_marks)}</>}
      </span>
      {q.subject && <span>{q.subject}</span>}
      {q.chapters.map((c) => (
        <Badge key={c} tone="neutral">
          {c}
        </Badge>
      ))}
      {q.repeats > 0 && (
        <Badge tone="warning" title="Confirmed exact or near repeats in other papers">
          <Repeat2 className="size-3" aria-hidden /> Asked {q.repeats + 1}×
        </Badge>
      )}
      {q.origin === "PRIVATE_UPLOAD" && <Badge tone="primary">Your upload · private</Badge>}
      {q.is_demo && <DemoBadge />}
    </div>
  );
}

/** Answer input for each question type. Keyboard and screen reader friendly:
 * MCQ is a radio group, MSQ a checkbox group, NAT a decimal text field. */
export function AnswerInput({
  qid,
  qtype,
  options,
  value,
  onChange,
  disabled,
  reveal,
}: {
  qid: string;
  qtype: QType;
  options: Option[];
  value: Answer | null;
  onChange: (a: Answer | null) => void;
  disabled?: boolean;
  reveal?: AnswerSpec | null;
}) {
  if (qtype === "NAT") {
    return (
      <div className="max-w-xs">
        <label htmlFor={`nat-${qid}`} className="mb-1.5 block text-sm font-medium">
          Your answer
        </label>
        <input
          id={`nat-${qid}`}
          inputMode="decimal"
          autoComplete="off"
          value={value?.value ?? ""}
          disabled={disabled}
          onChange={(e) => {
            const v = e.target.value.replace(/[^0-9.\-]/g, "").slice(0, 20);
            onChange(v ? { value: v } : null);
          }}
          placeholder="Enter a number"
          className={cx(inputClass, "h-12 text-lg tabular-nums")}
        />
        {reveal && <p className="mt-2 text-sm">Accepted answer: <strong className="tabular-nums">{specText(reveal)}</strong></p>}
      </div>
    );
  }
  const multi = qtype === "MSQ";
  const chosen = new Set(multi ? (value?.choices ?? []) : value?.choice ? [value.choice] : []);
  const correct = new Set(reveal ? (Array.isArray(reveal.correct) ? reveal.correct : [reveal.correct ?? ""]) : []);
  return (
    <fieldset>
      <legend className="sr-only">{multi ? "Choose all correct options" : "Choose one option"}</legend>
      {multi && <p className="mb-2 text-sm text-muted">Select all that apply.</p>}
      <div className="space-y-2">
        {options.map((o) => {
          const on = chosen.has(o.key);
          const isRight = reveal && correct.has(o.key);
          const isWrong = reveal && on && !correct.has(o.key);
          return (
            <label
              key={o.key}
              className={cx(
                "flex cursor-pointer items-start gap-3 rounded-md border bg-content p-3 transition-colors sm:p-3.5",
                !reveal && on && "border-primary bg-primary-soft/60",
                !reveal && !on && "border-line hover:border-primary/50",
                isRight && "border-success bg-success-soft",
                isWrong && "border-error bg-error-soft",
                reveal && !isRight && !isWrong && "border-line opacity-80",
                disabled && "cursor-default",
              )}
            >
              <input
                type={multi ? "checkbox" : "radio"}
                name={`q-${qid}`}
                value={o.key}
                checked={on}
                disabled={disabled}
                onChange={() => {
                  if (multi) {
                    const next = new Set(chosen);
                    if (next.has(o.key)) next.delete(o.key);
                    else next.add(o.key);
                    onChange(next.size ? { choices: [...next].sort() } : null);
                  } else {
                    onChange({ choice: o.key });
                  }
                }}
                className="sr-only"
              />
              <span
                aria-hidden
                className={cx(
                  "grid size-7 shrink-0 place-items-center border text-sm font-semibold",
                  multi ? "rounded-sm" : "rounded-full",
                  on ? "border-primary bg-primary text-white" : "border-line bg-page text-ink",
                  isRight && "border-success bg-success text-white",
                  isWrong && "border-error bg-error text-white",
                )}
              >
                {o.key}
              </span>
              <span className="prose-q min-w-0 flex-1 pt-0.5 text-base">{o.text}</span>
              {isRight && (
                <span className="flex items-center gap-1 pt-1 text-sm font-medium text-success">
                  <Check className="size-4" aria-hidden /> Correct
                </span>
              )}
              {isWrong && (
                <span className="flex items-center gap-1 pt-1 text-sm font-medium text-error">
                  <X className="size-4" aria-hidden /> Your choice
                </span>
              )}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

export function SolutionView({ s }: { s: Solution }) {
  const ai = s.origin === "AI_GENERATED";
  return (
    <div className={cx("rounded-md border p-4", ai ? "border-primary/25 bg-primary-soft/40" : "border-line bg-page/60")}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        {ai ? (
          <Badge tone="primary" title="Written by a language model; not checked by a reviewer">
            <Sparkles className="size-3" aria-hidden /> AI-generated explanation · not reviewer-verified
          </Badge>
        ) : (
          <Badge tone={s.verified ? "success" : "neutral"}>
            {s.verified && <Check className="size-3" aria-hidden />}
            {{ OFFICIAL: "Official solution", LICENSED: "Licensed solution" }[s.origin] ?? "Expert solution"}
            {s.verified ? " · verified" : ""}
          </Badge>
        )}
        {ai && s.model && <span className="text-xs text-muted">{s.model}</span>}
      </div>
      <div className="prose-q measure text-[15px]">{s.body}</div>
    </div>
  );
}

export function SourceLine({ q }: { q: QuestionCard }) {
  if (!q.source) return null;
  return (
    <p className="text-xs text-muted">
      Source: {q.source}
      {q.attribution ? ` — ${q.attribution}` : ""} · {originLabel[q.origin] ?? q.origin}
    </p>
  );
}

export function BookmarkButton({ q }: { q: QuestionCard }) {
  const { status, api } = useSession();
  const [on, setOn] = useState(q.bookmarked);
  const [busy, setBusy] = useState(false);
  if (status !== "authenticated") return null;
  return (
    <button
      onClick={async () => {
        setBusy(true);
        try {
          await api(`/questions/${q.id}/bookmark`, { method: on ? "DELETE" : "PUT" });
          setOn(!on);
        } finally {
          setBusy(false);
        }
      }}
      disabled={busy}
      aria-pressed={on}
      className="inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm text-primary hover:bg-primary-soft disabled:opacity-60"
    >
      {on ? <BookmarkCheck className="size-4" aria-hidden /> : <Bookmark className="size-4" aria-hidden />}
      {on ? "Saved" : "Save"}
    </button>
  );
}

/** Untimed practice: answer, check against the key, then read the solution. */
export function Practice({ q, compact }: { q: QuestionCard; compact?: boolean }) {
  const { status, api } = useSession();
  const ai = useApi<{ enabled: boolean }>("/ai/status", { staleTime: 300_000 });
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [result, setResult] = useState<CheckResult | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [explaining, setExplaining] = useState(false);

  const check = async () => {
    setBusy(true);
    setError(null);
    try {
      setResult(await api<CheckResult>(`/questions/${q.id}/check`, { body: { answer } }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const explain = async () => {
    setExplaining(true);
    setError(null);
    try {
      const s = await api<Solution>(`/questions/${q.id}/explain`, { method: "POST" });
      setResult((r) => (r ? { ...r, solutions: [...r.solutions.filter((x) => x.id !== s.id), s] } : r));
    } catch (e) {
      setError(e);
    } finally {
      setExplaining(false);
    }
  };

  const hasAI = result?.solutions.some((s) => s.origin === "AI_GENERATED");

  return (
    <div className="space-y-4">
      <p className={cx("prose-q text-ink", compact && "line-clamp-none")}>{q.stem}</p>
      <AnswerInput
        qid={q.id}
        qtype={q.qtype}
        options={q.options}
        value={answer}
        onChange={(a) => {
          setAnswer(a);
          setResult(null);
        }}
        reveal={result?.answer_spec}
      />
      <div className="flex flex-wrap items-center gap-2">
        {!result ? (
          <Button onClick={check} busy={busy} disabled={!answer}>
            Check answer
          </Button>
        ) : (
          <>
            <span
              role="status"
              className={cx(
                "inline-flex items-center gap-1.5 rounded-md px-3 py-2 text-sm font-semibold",
                result.correct ? "bg-success-soft text-success" : "bg-error-soft text-error",
              )}
            >
              {result.correct ? <Check className="size-4" aria-hidden /> : <X className="size-4" aria-hidden />}
              {result.correct ? "Correct" : `Not quite — the answer is ${specText(result.answer_spec)}`}
            </span>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setAnswer(null);
                setResult(null);
              }}
            >
              Try again
            </Button>
          </>
        )}
      </div>
      {error ? <ErrorNotice error={error} /> : null}
      {result && (
        <div className="space-y-3">
          {result.solutions.length === 0 && !hasAI && <p className="text-sm text-muted">No reviewed solution has been published for this question yet.</p>}
          {result.solutions.map((s) => (
            <SolutionView key={s.id} s={s} />
          ))}
          {!hasAI && ai.data?.enabled && q.origin !== "PRIVATE_UPLOAD" && (
            status === "authenticated" ? (
              <Button variant="secondary" size="sm" onClick={explain} busy={explaining}>
                <Sparkles className="size-4" aria-hidden /> Explain step by step with AI
              </Button>
            ) : (
              <p className="text-sm text-muted">
                <Link href="/login" className="font-medium text-primary hover:underline">
                  Sign in
                </Link>{" "}
                to ask for an AI explanation.
              </p>
            )
          )}
        </div>
      )}
    </div>
  );
}

export function SimilarList({ items }: { items: Similar[] }) {
  if (!items.length) return null;
  return (
    <ul className="space-y-2">
      {items.map((s) => {
        const info = repetitionInfo[s.category];
        return (
          <li key={s.id}>
            <Link href={`/questions/${s.id}`} className="block rounded-md border border-line bg-content p-3 hover:border-primary">
              <div className="mb-1 flex flex-wrap items-center gap-2 text-sm">
                <Badge tone={info?.tone ?? "neutral"}>{info?.label ?? s.category}</Badge>
                <span className="text-muted">{s.paper_title ?? s.year ?? ""}</span>
                <span className="ml-auto text-xs tabular-nums text-muted">similarity {num(s.score)}</span>
              </div>
              <p className="line-clamp-2 text-sm">{s.stem}</p>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function isApiError(e: unknown, status: number): boolean {
  return e instanceof ApiError && e.status === status;
}

