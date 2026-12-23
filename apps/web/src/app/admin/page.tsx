"use client";

import Link from "next/link";
import { Badge, ErrorNotice, Loading, Section, Stat, Table, Td, Th } from "@/components/ui";
import { pct } from "@/lib/format";
import { useApi } from "@/lib/hooks";

interface System {
  ai: {
    provider: string;
    enabled: boolean;
    tokens_this_month: number;
    monthly_budget: number;
    usage: { task: string; calls: number; tokens: number; cached: number }[];
  };
  jobs: Record<string, number>;
  queues: { questions_in_review: number; links_proposed: number; complaints_open: number };
  chapters: number;
}

export default function Page() {
  const s = useApi<System>("/admin/system", { auth: true, staleTime: 0, refetchInterval: 10_000 });
  if (s.isLoading) return <Loading rows={4} />;
  if (s.error || !s.data) return <ErrorNotice error={s.error} />;
  const d = s.data;
  return (
    <div className="space-y-10">
      <div className="grid gap-3 sm:grid-cols-3">
        <Link href="/admin/review"><Stat label="Questions awaiting review" value={d.queues.questions_in_review} /></Link>
        <Link href="/admin/links"><Stat label="Proposed repetition links" value={d.queues.links_proposed} /></Link>
        <Link href="/admin/complaints"><Stat label="Open copyright complaints" value={d.queues.complaints_open} /></Link>
      </div>
      <Section title="AI gateway" description="Every model call goes through one gateway: cached, metered against a monthly budget, and behind a circuit breaker.">
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat label="Provider" value={<span className="text-lg">{d.ai.provider}</span>} note={d.ai.enabled ? "Enabled" : "Local rules only — no external calls"} />
          <Stat label="Tokens this month" value={d.ai.tokens_this_month.toLocaleString("en-IN")} note={`of ${d.ai.monthly_budget.toLocaleString("en-IN")} budget (${pct(d.ai.tokens_this_month / d.ai.monthly_budget, 1)})`} />
          <Stat label="Syllabus chapters" value={d.chapters} />
        </div>
        {d.ai.usage.length > 0 && (
          <Table>
            <thead><tr><Th>Task</Th><Th className="text-right">Calls</Th><Th className="text-right">Served from cache</Th><Th className="text-right">Tokens</Th></tr></thead>
            <tbody>
              {d.ai.usage.map((u) => (
                <tr key={u.task}>
                  <Td className="font-medium">{u.task}</Td>
                  <Td className="text-right tabular-nums">{u.calls}</Td>
                  <Td className="text-right tabular-nums">{u.cached}</Td>
                  <Td className="text-right tabular-nums">{u.tokens.toLocaleString("en-IN")}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
      <Section title="Background jobs" description="PostgreSQL-backed queue: classification, similarity and document analysis.">
        <div className="flex flex-wrap gap-2">
          {Object.keys(d.jobs).length === 0 && <span className="text-sm text-muted">No jobs recorded.</span>}
          {Object.entries(d.jobs).map(([k, v]) => (
            <Badge key={k} tone={k === "DEAD" ? "error" : k === "DONE" ? "success" : "neutral"}>
              {k.toLowerCase()} · {v}
            </Badge>
          ))}
        </div>
      </Section>
    </div>
  );
}
