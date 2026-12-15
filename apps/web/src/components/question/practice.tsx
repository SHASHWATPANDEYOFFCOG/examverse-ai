"use client";

import { Banner, Button, SubmitButton } from "@examverse/ui";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useId, useState, type ReactNode } from "react";

import { useOnline } from "@/components/shell";
import { api, call, errorMessage, type Schemas } from "@/lib/api";
import { keyKindLabel, resultLabel } from "@/lib/labels";
import type { AnswerSpec, InnerSpec } from "@/lib/question-spec";
import { useMe } from "@/lib/session";

/*
 * Practice mode (spec E, ADR-040): the student answers, the API scores the answer against the authoritative key and
 * only then reveals it. Never used for live mock attempts. Question text is rendered on the server above this island,
 * so this component handles labels and inputs only.
 */
type Answer = Record<string, unknown>;
type CheckOut = Schemas["CheckOut"];

const choice =
  "flex min-h-11 items-center gap-3 rounded-sm border border-border px-3 py-2 has-[:checked]:border-primary";

function toggle(list: string[], value: string, on: boolean): string[] {
  return on ? [...new Set([...list, value])] : list.filter((v) => v !== value);
}

function Inputs({
  spec,
  answer,
  set,
  disabled,
}: {
  spec: InnerSpec;
  answer: Answer;
  set: (a: Answer) => void;
  disabled: boolean;
}) {
  const name = useId();
  switch (spec.type) {
    case "MCQ":
    case "ASSERTION_REASON":
    case "CODING": {
      if (spec.type === "CODING" && spec.mode === "OUTPUT")
        return (
          <label className="flex flex-col gap-1">
            <span className="font-medium">Program output</span>
            <textarea
              className="min-h-24 rounded-md border border-border-strong bg-content p-2 font-mono"
              maxLength={5000}
              disabled={disabled}
              value={(answer.output as string) ?? ""}
              onChange={(e) => set({ output: e.target.value })}
            />
          </label>
        );
      const labels = spec.type === "CODING" ? (spec.option_labels ?? []) : spec.option_labels;
      return (
        <fieldset className="flex flex-col gap-2" disabled={disabled}>
          <legend className="mb-1 font-medium">Your answer</legend>
          {labels.map((l) => (
            <label key={l} className={choice}>
              <input type="radio" name={name} checked={answer.option === l} onChange={() => set({ option: l })} />
              Option {l}
            </label>
          ))}
        </fieldset>
      );
    }
    case "MSQ": {
      const picked = (answer.options as string[]) ?? [];
      return (
        <fieldset className="flex flex-col gap-2" disabled={disabled}>
          <legend className="mb-1 font-medium">Your answer (choose all that apply)</legend>
          {spec.option_labels.map((l) => (
            <label key={l} className={choice}>
              <input
                type="checkbox"
                checked={picked.includes(l)}
                onChange={(e) => set({ options: toggle(picked, l, e.target.checked) })}
              />
              Option {l}
            </label>
          ))}
        </fieldset>
      );
    }
    case "NAT":
      return (
        <label className="flex flex-col gap-1">
          <span className="font-medium">Your answer{spec.unit ? ` (${spec.unit})` : ""}</span>
          <input
            inputMode={spec.value_kind === "INTEGER" ? "numeric" : "decimal"}
            className="min-h-11 max-w-xs rounded-md border border-border-strong bg-content px-3"
            maxLength={40}
            disabled={disabled}
            value={(answer.value as string) ?? ""}
            onChange={(e) => set({ value: e.target.value.trim() })}
          />
        </label>
      );
    case "TRUE_FALSE":
      return (
        <fieldset className="flex flex-col gap-2" disabled={disabled}>
          <legend className="mb-1 font-medium">Your answer</legend>
          {[true, false].map((v) => (
            <label key={String(v)} className={choice}>
              <input type="radio" name={name} checked={answer.value === v} onChange={() => set({ value: v })} />
              {v ? "True" : "False"}
            </label>
          ))}
        </fieldset>
      );
    case "FILL_BLANK": {
      const blanks = (answer.blanks as Record<string, string>) ?? {};
      return (
        <div className="flex flex-col gap-2">
          {spec.blanks.map((b, i) => (
            <label key={b.id} className="flex flex-col gap-1">
              <span className="font-medium">Blank {i + 1}</span>
              <input
                inputMode={b.kind === "NUMBER" ? "decimal" : "text"}
                className="min-h-11 max-w-md rounded-md border border-border-strong bg-content px-3"
                maxLength={200}
                disabled={disabled}
                value={blanks[b.id] ?? ""}
                onChange={(e) => set({ blanks: { ...blanks, [b.id]: e.target.value } })}
              />
            </label>
          ))}
        </div>
      );
    }
    case "MATCH":
    case "MATRIX_MATCH": {
      const rows = spec.type === "MATCH" ? spec.left_labels : spec.row_labels;
      const cols = spec.type === "MATCH" ? spec.right_labels : spec.col_labels;
      const field = spec.type === "MATCH" ? "pairs" : "cells";
      const single = spec.type === "MATCH" && spec.one_to_one;
      const map = (answer[field] as Record<string, string[]>) ?? {};
      return (
        <div className="flex flex-col gap-3">
          {rows.map((r) => (
            <fieldset key={r} className="flex flex-wrap items-center gap-2" disabled={disabled}>
              <legend className="mb-1 w-full font-medium">
                {spec.type === "MATCH" ? `List I item ${r} matches` : `Row ${r}`}
              </legend>
              {cols.map((c) => (
                <label key={c} className={choice}>
                  <input
                    type={single ? "radio" : "checkbox"}
                    name={`${name}-${r}`}
                    checked={(map[r] ?? []).includes(c)}
                    onChange={(e) =>
                      set({ [field]: { ...map, [r]: single ? [c] : toggle(map[r] ?? [], c, e.target.checked) } })
                    }
                  />
                  {c}
                </label>
              ))}
            </fieldset>
          ))}
        </div>
      );
    }
    case "DESCRIPTIVE":
      return (
        <label className="flex flex-col gap-1">
          <span className="font-medium">Your answer</span>
          <textarea
            className="min-h-40 rounded-md border border-border-strong bg-content p-2"
            maxLength={50000}
            disabled={disabled}
            value={(answer.text as string) ?? ""}
            onChange={(e) => set({ text: e.target.value })}
          />
          <span className="text-sm text-muted">
            Written answers are not marked automatically. You will see the model answer, if one is recorded.
          </span>
        </label>
      );
  }
}

/** The answer as the API expects it (ADR-039), or null while it is incomplete. */
export function buildResponse(spec: InnerSpec, a: Answer): Answer | null {
  switch (spec.type) {
    case "MCQ":
    case "ASSERTION_REASON":
      return typeof a.option === "string" ? { type: spec.type, option: a.option } : null;
    case "MSQ":
      return Array.isArray(a.options) && a.options.length ? { type: "MSQ", options: a.options } : null;
    case "NAT":
      return typeof a.value === "string" && a.value ? { type: "NAT", value: a.value } : null;
    case "TRUE_FALSE":
      return typeof a.value === "boolean" ? { type: "TRUE_FALSE", value: a.value } : null;
    case "FILL_BLANK": {
      const blanks = (a.blanks as Record<string, string>) ?? {};
      const filled = Object.fromEntries(spec.blanks.map((b) => [b.id, (blanks[b.id] ?? "").trim()]));
      return Object.values(filled).some(Boolean) ? { type: "FILL_BLANK", blanks: filled } : null;
    }
    case "MATCH":
    case "MATRIX_MATCH": {
      const field = spec.type === "MATCH" ? "pairs" : "cells";
      const map = Object.fromEntries(
        Object.entries((a[field] as Record<string, string[]>) ?? {}).filter(([, v]) => v.length),
      );
      return Object.keys(map).length ? { type: spec.type, [field]: map } : null;
    }
    case "DESCRIPTIVE":
      return typeof a.text === "string" && a.text.trim() ? { type: "DESCRIPTIVE", text: a.text } : null;
    case "CODING":
      if (spec.mode === "OUTPUT")
        return typeof a.output === "string" && a.output ? { type: "CODING", output: a.output } : null;
      return typeof a.option === "string" ? { type: "CODING", option: a.option } : null;
  }
}

function rule(r: Record<string, string>): string {
  if (r.kind === "EXACT") return `${r.value}`;
  if (r.kind === "RANGE") return `from ${r.min} to ${r.max}`;
  if (r.kind === "ABS_TOL") return `${r.value} ± ${r.tol}`;
  if (r.kind === "REL_TOL") return `${r.value} ± ${Number(r.tol) * 100}%`;
  return "—";
}

/** The revealed key in words. */
export function describeKey(key: Record<string, unknown>): ReactNode {
  const k = (key.inner as Record<string, unknown> | undefined) ?? key;
  switch (k.type) {
    case "MCQ":
    case "ASSERTION_REASON":
    case "MSQ":
      return `Option ${(k.correct as string[]).join(", ")}`;
    case "NAT":
      return `Accepted: ${(k.accepted as Record<string, string>[]).map(rule).join(" or ")}`;
    case "MATCH":
    case "MATRIX_MATCH":
      return Object.entries((k.pairs ?? k.cells) as Record<string, string[]>)
        .map(([l, r]) => `${l} → ${r.join(", ") || "none"}`)
        .join("; ");
    case "FILL_BLANK":
      return Object.entries(k.blanks as Record<string, { accepted: (string | Record<string, string>)[] }>)
        .map(
          ([, b], i) => `Blank ${i + 1}: ${b.accepted.map((x) => (typeof x === "string" ? x : rule(x))).join(" or ")}`,
        )
        .join("; ");
    case "TRUE_FALSE":
      return k.value ? "True" : "False";
    case "DESCRIPTIVE":
      return k.model_answer_md ? (
        <span className="whitespace-pre-wrap">{k.model_answer_md as string}</span>
      ) : (
        "No model answer is recorded."
      );
    case "CODING":
      return k.correct ? (
        `Option ${(k.correct as string[]).join(", ")}`
      ) : (
        <code className="whitespace-pre-wrap">{String(k.expected_output ?? "")}</code>
      );
    default:
      return "The key cannot be displayed in this version of the app.";
  }
}

const RESULT_GLYPH: Record<string, string> = {
  CORRECT: "✓",
  PARTIAL: "◐",
  WRONG: "✕",
  UNATTEMPTED: "○",
  NEEDS_REVIEW: "?",
};

export function Practice({ questionId, spec }: { questionId: string; spec: AnswerSpec }) {
  const inner = spec.type === "PASSAGE_SET_ITEM" || spec.type === "CASE_STUDY_ITEM" ? spec.inner : spec;
  const [answer, setAnswer] = useState<Answer>({});
  const online = useOnline();
  const pathname = usePathname();
  const { data: me, isPending: mePending } = useMe();
  const check = useMutation({
    mutationFn: (response: Answer) =>
      call(() =>
        api.POST("/api/v1/questions/{question_id}/check", {
          params: { path: { question_id: questionId } },
          body: { response },
        }),
      ),
  });
  const built = buildResponse(inner, answer);
  const response = built && inner !== spec ? { type: spec.type, inner: built } : built;
  const result: CheckOut | undefined = check.data?.data;
  const locked = check.isSuccess;

  return (
    <section
      aria-labelledby="practice"
      className="flex flex-col gap-4 rounded-sm border border-border bg-content p-4 md:p-6"
    >
      <h2 id="practice" className="text-xl font-semibold">
        Practise
      </h2>
      {mePending ? null : !me ? (
        <p>
          <Link
            href={`/login?next=${encodeURIComponent(pathname)}`}
            className="text-primary underline underline-offset-4"
          >
            Sign in
          </Link>{" "}
          to check your answer. The answer key is shown only after you answer.
        </p>
      ) : (
        <form
          method="post"
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (response) check.mutate(response);
          }}
        >
          <Inputs
            spec={inner}
            answer={answer}
            set={(a) => setAnswer((prev) => ({ ...prev, ...a }))}
            disabled={locked || check.isPending}
          />
          {!locked ? (
            <div className="flex flex-col gap-2">
              <SubmitButton className="self-start" disabled={!response || !online} loading={check.isPending}>
                Check answer
              </SubmitButton>
              {!online ? <p className="text-sm text-muted">You are offline. Checking needs a connection.</p> : null}
              {!response && online ? <p className="text-sm text-muted">Answer the question to check it.</p> : null}
            </div>
          ) : (
            <Button
              type="button"
              variant="secondary"
              className="self-start"
              onClick={() => {
                check.reset();
                setAnswer({});
              }}
            >
              Try again
            </Button>
          )}
        </form>
      )}
      <div aria-live="polite">
        {check.isError ? (
          <Banner tone="error" title="Your answer could not be checked">
            {errorMessage(check.error, "Try again in a moment.")}
          </Banner>
        ) : null}
        {result ? (
          <div className="flex flex-col gap-2 border-t border-border pt-4">
            <p className="text-lg font-semibold">
              <span
                aria-hidden="true"
                className={
                  result.correct ? "text-success" : result.result === "WRONG" ? "text-error" : "text-warning-text"
                }
              >
                {RESULT_GLYPH[result.result] ?? "•"}{" "}
              </span>
              {resultLabel(result.result)}
              {result.marks_preview != null
                ? ` · ${Number(result.marks_preview) > 0 ? "+" : ""}${result.marks_preview} marks under the official scheme`
                : ""}
            </p>
            <p>
              <span className="font-medium">{keyKindLabel(result.key_kind)}:</span> {describeKey(result.key)}
            </p>
          </div>
        ) : null}
      </div>
    </section>
  );
}
