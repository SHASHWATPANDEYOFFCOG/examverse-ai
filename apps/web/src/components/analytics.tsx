"use client";

import { Fragment } from "react";
import { date, pct } from "@/lib/format";
import type { ExamAnalytics, GroupStat } from "@/lib/types";
import { Badge, cx, Notice, Table, Td, Th } from "./ui";

/** States how much of the record the numbers below are based on. */
export function CompletenessNote({ c }: { c: ExamAnalytics["completeness"] }) {
  const body = (
    <>
      Based on {c.questions} of {c.questions_expected} expected questions ({pct(c.completeness)}) from {c.papers_verified}{" "}
      of {c.papers_total} verified papers
      {c.years_covered.length > 0 && (
        <>
          {" "}
          ({c.years_covered[0]}–{c.years_covered[c.years_covered.length - 1]})
        </>
      )}
      . Only reviewer-confirmed chapter tags count. Last updated {date(c.last_updated)}.
    </>
  );
  return c.insufficient ? (
    <Notice tone="warning" title="Not enough verified data for trends yet">
      {body} Trends need at least three verified papers and 80% completeness.
    </Notice>
  ) : (
    <Notice tone="info" title="Data completeness">
      {body}
    </Notice>
  );
}

/** Chapter frequency as a table with an inline bar: the numbers stay readable
 * and the bar only supports them. */
export function ChapterFrequencyTable({ rows, limit }: { rows: ExamAnalytics["chapters"]; limit?: number }) {
  const shown = limit ? rows.slice(0, limit) : rows;
  const max = Math.max(...shown.map((r) => r.questions), 1);
  return (
    <Table>
      <caption className="sr-only">Questions per chapter across verified papers</caption>
      <thead>
        <tr>
          <Th>Chapter</Th>
          <Th className="hidden sm:table-cell">Subject</Th>
          <Th className="w-[38%]">Questions</Th>
          <Th className="hidden md:table-cell">Years asked</Th>
        </tr>
      </thead>
      <tbody>
        {shown.map((r) => (
          <tr key={`${r.subject}/${r.chapter}`} className="hover:bg-soft/40">
            <Td className="font-medium">
              {r.chapter}
              <span className="block text-xs font-normal text-muted sm:hidden">{r.subject}</span>
            </Td>
            <Td className="hidden text-muted sm:table-cell">{r.subject}</Td>
            <Td>
              <div className="flex items-center gap-2">
                <div className="h-2 flex-1 rounded-sm bg-soft" aria-hidden>
                  <div className="h-2 rounded-sm bg-primary" style={{ width: `${(r.questions / max) * 100}%` }} />
                </div>
                <span className="w-16 shrink-0 text-right tabular-nums">
                  {r.questions} <span className="text-xs text-muted">({pct(r.share)})</span>
                </span>
              </div>
            </Td>
            <Td className="hidden text-muted tabular-nums md:table-cell">{r.years.join(", ")}</Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

const ramp = ["#f1f4f8", "#d3deeb", "#a9bfd8", "#8eaccf", "#3f6c9b", "#17365d"];

/** Subject × year heat table: one sequential hue, value printed in every cell. */
export function YearSubjectHeatmap({ data }: { data: ExamAnalytics["year_subject"] }) {
  const subjects = [...new Set(data.flatMap((d) => Object.keys(d.subjects)))].sort();
  const max = Math.max(1, ...data.flatMap((d) => Object.values(d.subjects)));
  return (
    <div className="overflow-x-auto rounded-lg border border-line bg-content">
      <table className="w-full border-separate border-spacing-0.5 p-2 text-sm">
        <caption className="sr-only">Questions per subject in each year</caption>
        <thead>
          <tr>
            <th scope="col" className="sticky left-0 bg-content px-2 py-1 text-left text-xs font-semibold text-muted">
              Subject
            </th>
            {data.map((d) => (
              <th key={d.year} scope="col" className="px-2 py-1 text-center text-xs font-semibold text-muted">
                {d.year}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {subjects.map((s) => (
            <tr key={s}>
              <th scope="row" className="sticky left-0 bg-content px-2 py-1 text-left font-normal whitespace-nowrap">
                {s}
              </th>
              {data.map((d) => {
                const v = d.subjects[s] ?? 0;
                const step = v === 0 ? 0 : Math.min(ramp.length - 1, Math.ceil((v / max) * (ramp.length - 1)));
                return (
                  <td
                    key={d.year}
                    className={cx("h-9 min-w-14 rounded-sm text-center tabular-nums", step >= 4 ? "text-white" : "text-ink")}
                    style={{ background: ramp[step] }}
                  >
                    {v === 0 ? <span className="text-muted">–</span> : v}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const repetitionInfo: Record<string, { label: string; tone: "error" | "warning" | "primary"; text: string }> = {
  EXACT: { label: "Exact repeat", tone: "error", text: "The same question, word for word, asked again." },
  NEAR: { label: "Near repeat", tone: "warning", text: "Same structure with changed numbers or wording." },
  CONCEPT: { label: "Same concept", tone: "primary", text: "A different question testing the same idea." },
};

export function RepetitionSummary({ counts }: { counts: Record<string, number> }) {
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {(["EXACT", "NEAR", "CONCEPT"] as const).map((k) => (
        <div key={k} className="rounded-lg border border-line bg-content p-4">
          <div className="flex items-center justify-between">
            <Badge tone={repetitionInfo[k].tone}>{repetitionInfo[k].label}</Badge>
            <span className="font-serif text-2xl font-semibold tabular-nums text-primary-deep">{counts[k] ?? 0}</span>
          </div>
          <p className="mt-2 text-sm text-muted">{repetitionInfo[k].text}</p>
        </div>
      ))}
    </div>
  );
}

/** A compact distribution (question types, difficulty) as labelled bars. */
export function Distribution({ title, data, labels }: { title: string; data: Record<string, number>; labels?: Record<string, string> }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0) || 1;
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  return (
    <div className="rounded-lg border border-line bg-content p-4">
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      <dl className="mt-3 space-y-2.5">
        {entries.map(([k, v]) => (
          <Fragment key={k}>
            <div className="flex items-baseline justify-between text-sm">
              <dt>{labels?.[k] ?? k.charAt(0).toUpperCase() + k.slice(1)}</dt>
              <dd className="tabular-nums text-muted">
                {v} · {pct(v / total)}
              </dd>
            </div>
            <div className="h-1.5 rounded-sm bg-soft" aria-hidden>
              <div className="h-1.5 rounded-sm bg-primary" style={{ width: `${(v / total) * 100}%` }} />
            </div>
          </Fragment>
        ))}
      </dl>
    </div>
  );
}

/** Accuracy per group (subject or chapter) with attempted/correct counts. */
export function AccuracyTable({ rows, label }: { rows: GroupStat[]; label: string }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>{label}</Th>
          <Th className="text-right">Correct / attempted</Th>
          <Th className="w-[34%]">Accuracy</Th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const a = r.accuracy;
          const tone = a === null ? "bg-soft" : a >= 0.8 ? "bg-success" : a < 0.5 ? "bg-error" : "bg-warning";
          return (
            <tr key={r.id ?? r.name}>
              <Td className="font-medium">{r.name}</Td>
              <Td className="text-right tabular-nums">
                {r.correct} / {r.attempted}
                <span className="text-muted"> of {r.total}</span>
              </Td>
              <Td>
                <div className="flex items-center gap-2">
                  <div className="h-2 flex-1 rounded-sm bg-soft" aria-hidden>
                    <div className={cx("h-2 rounded-sm", tone)} style={{ width: `${(a ?? 0) * 100}%` }} />
                  </div>
                  <span className="w-12 text-right tabular-nums">{pct(a)}</span>
                </div>
              </Td>
            </tr>
          );
        })}
      </tbody>
    </Table>
  );
}
