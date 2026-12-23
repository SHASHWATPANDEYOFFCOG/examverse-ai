"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Check, Sparkles, X } from "lucide-react";
import { useState } from "react";
import { QuestionMeta, SimilarList, SolutionView } from "@/components/question";
import { Badge, Button, Card, Empty, ErrorNotice, inputClass, Loading } from "@/components/ui";
import { num, specText } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { ReviewItem } from "@/lib/types";

type Item = ReviewItem & { version: number; syllabus: { id: string; name: string; chapters: { id: string; name: string }[] }[] };

export default function Page() {
  const q = useApi<Item[]>("/admin/review?limit=50", { auth: true, staleTime: 0 });
  if (q.isLoading) return <Loading rows={4} />;
  if (q.error) return <ErrorNotice error={q.error} />;
  if (!q.data?.length) return <Empty title="The review queue is empty">New questions appear here after classification and similarity checks.</Empty>;
  return (
    <div className="space-y-6">
      <p className="text-sm text-muted">{q.data.length} question{q.data.length === 1 ? "" : "s"}, least certain first. Approving publishes the question with the chapters you confirm.</p>
      {q.data.map((item) => <ReviewCard key={item.question.id} item={item} />)}
    </div>
  );
}

const priorityTone = { high: "error", normal: "warning", low: "neutral" } as const;

function ReviewCard({ item }: { item: Item }) {
  const { api } = useSession();
  const qc = useQueryClient();
  const proposed = [...new Set(item.classifications.filter((c) => c.chapter_id && c.decision === "PROPOSED").map((c) => c.chapter_id as string))];
  const [chapters, setChapters] = useState<string[]>(proposed.slice(0, 1));
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<unknown>(null);
  const q = item.question;
  const syllabus = [...(item.syllabus ?? [])].sort(
    (a, b) => Number(b.chapters.some((c) => proposed.includes(c.id))) - Number(a.chapters.some((c) => proposed.includes(c.id))),
  );
  const names = new Map(syllabus.flatMap((s) => s.chapters.map((c) => [c.id, c.name] as const)));

  const act = async (kind: "approve" | "reject") => {
    setBusy(kind);
    setError(null);
    try {
      await api(`/admin/questions/${q.id}/${kind}`, {
        body: kind === "approve" ? { chapter_ids: chapters, version: item.version } : { reason, version: item.version },
      });
      qc.invalidateQueries({ queryKey: ["/admin/review?limit=50"] });
    } catch (e) {
      setError(e);
      setBusy(null);
    }
  };

  const toggle = (id: string) =>
    setChapters((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length >= 3 ? s : [...s, id]));

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-2 border-b border-line bg-soft/40 px-5 py-3">
        <Badge tone={priorityTone[item.priority as keyof typeof priorityTone] ?? "neutral"}>{item.priority} priority</Badge>
        <QuestionMeta q={q} />
      </div>
      <div className="grid gap-6 p-5 lg:grid-cols-2">
        <div className="space-y-4">
          <p className="prose-q text-base">{q.stem}</p>
          {q.options.length > 0 && (
            <ul className="space-y-1 text-sm">
              {q.options.map((o) => <li key={o.key}><span className="font-semibold">({o.key})</span> {o.text}</li>)}
            </ul>
          )}
          <p className="text-sm">Key: <strong>{specText(q.answer_spec)}</strong></p>
          {q.solutions.map((s) => <SolutionView key={s.id} s={s} />)}
          {item.links.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold">Similar published questions</h3>
              <SimilarList items={item.links} />
            </div>
          )}
        </div>
        <div className="space-y-4">
          <div>
            <h3 className="mb-2 text-sm font-semibold">Classifier evidence</h3>
            <ul className="space-y-2">
              {item.classifications.map((c) => (
                <li key={c.id} className="rounded-md border border-line p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{c.chapter_name ?? c.suggestion ?? "No chapter"}</span>
                    <Badge tone={c.method === "llm" ? "primary" : "neutral"}>
                      {c.method === "llm" && <Sparkles className="size-3" aria-hidden />}
                      {c.method}{c.model ? ` · ${c.model}` : ""}
                    </Badge>
                    <span className="ml-auto tabular-nums text-muted">confidence {num(c.confidence)}</span>
                  </div>
                  {c.rationale && <p className="mt-1 text-muted">{c.rationale}</p>}
                </li>
              ))}
            </ul>
          </div>
          <fieldset>
            <legend className="mb-2 text-sm font-semibold">Confirm chapters (up to three)</legend>
            <p className="mb-2 text-sm">
              Selected:{" "}
              {chapters.length ? <strong>{chapters.map((c) => names.get(c) ?? "").join(", ")}</strong> : <span className="text-muted">none</span>}
            </p>
            <div className="max-h-56 space-y-2 overflow-y-auto rounded-md border border-line p-3">
              {syllabus.map((s) => (
                <div key={s.id}>
                  <p className="text-xs font-semibold uppercase tracking-wider text-muted">{s.name}</p>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {s.chapters.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        aria-pressed={chapters.includes(c.id)}
                        onClick={() => toggle(c.id)}
                        className={`rounded-sm border px-2 py-0.5 text-sm ${chapters.includes(c.id) ? "border-primary bg-primary text-white" : proposed.includes(c.id) ? "border-accent bg-accent-soft" : "border-line hover:border-primary/60"}`}
                      >
                        {c.name}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <p className="mt-1 text-xs text-muted">Highlighted chapters were proposed by the classifier.</p>
          </fieldset>
          {error ? <ErrorNotice error={error} /> : null}
          <div className="flex flex-wrap items-start gap-2">
            <Button onClick={() => act("approve")} busy={busy === "approve"} disabled={!chapters.length || !!busy}>
              <Check className="size-4" aria-hidden /> Approve and publish
            </Button>
            <div className="flex min-w-60 flex-1 gap-2">
              <label htmlFor={`reason-${q.id}`} className="sr-only">Reason for rejection</label>
              <input id={`reason-${q.id}`} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason for rejection" className={`${inputClass} h-10`} />
              <Button variant="danger" onClick={() => act("reject")} busy={busy === "reject"} disabled={reason.trim().length < 3 || !!busy}>
                <X className="size-4" aria-hidden /> Reject
              </Button>
            </div>
          </div>
        </div>
      </div>
    </Card>
  );
}
