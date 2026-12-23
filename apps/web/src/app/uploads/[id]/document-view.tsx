"use client";

import { ChevronRight, Play } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { repetitionInfo } from "@/components/analytics";
import { Gate } from "@/components/gate";
import { Badge, Button, Card, Container, Empty, ErrorNotice, Field, inputClass, Loading, Notice, PageHeader, Section } from "@/components/ui";
import { rememberDevice } from "@/lib/attempt-store";
import { bytes, num } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { AttemptState, DocumentOut, MockOut } from "@/lib/types";
import { DocStatus } from "@/components/doc-status";

export function DocumentView({ id }: { id: string }) {
  return (
    <Gate>
      <View id={id} />
    </Gate>
  );
}

const groups = [
  ["EXACT", "Exact repeats"],
  ["NEAR", "Near repeats"],
  ["CONCEPT", "Same concept"],
  ["UNMATCHED", "New questions (needs an answer key in the file)"],
] as const;

function View({ id }: { id: string }) {
  const { api } = useSession();
  const router = useRouter();
  const doc = useApi<DocumentOut>(`/documents/${id}`, {
    auth: true,
    refetchInterval: (q) => (q.state.data && ["QUEUED", "PROCESSING"].includes(q.state.data.status) ? 2000 : false),
  });
  const [include, setInclude] = useState<string[]>(["EXACT", "NEAR", "CONCEPT"]);
  const [minutes, setMinutes] = useState(30);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  if (doc.isLoading) return <Container><Loading rows={4} /></Container>;
  if (doc.error || !doc.data) return <Container><ErrorNotice error={doc.error ?? new Error("Not found")} /></Container>;
  const d = doc.data;
  const qs = d.questions ?? [];

  const build = async () => {
    setBusy(true);
    setError(null);
    try {
      const mock = await api<MockOut>("/mocks/from-document", {
        body: { document_id: d.id, include, duration_minutes: minutes, negative_marking: true },
        headers: { "Idempotency-Key": crypto.randomUUID() },
      });
      const att = await api<AttemptState>(`/mocks/${mock.id}/attempts`, { method: "POST" });
      if (att.device_token) rememberDevice(att.id, att.device_token);
      router.push(`/attempts/${att.id}`);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <Link href="/uploads" className="hover:text-primary hover:underline">My papers</Link>
            <ChevronRight className="size-3.5" aria-hidden />
            <DocStatus status={d.status} />
          </>
        }
        title={d.filename}
        description={`${bytes(d.size_bytes)}${d.pages ? ` · ${d.pages} page${d.pages === 1 ? "" : "s"}` : ""} · ${qs.length} question${qs.length === 1 ? "" : "s"} read`}
      />
      <Container className="space-y-8">
        {(d.status === "QUEUED" || d.status === "PROCESSING") && (
          <Notice tone="info" title="Analysing your paper">Reading the questions and comparing them with earlier years. This page updates by itself.</Notice>
        )}
        {d.status === "FAILED" && <Notice tone="error" title="This file could not be read">{d.error ?? "Try a text-based PDF."}</Notice>}
        {d.status === "DONE" && (
          <>
            <div className="grid gap-3 sm:grid-cols-4">
              {(["EXACT", "NEAR", "CONCEPT", "OTHER"] as const).map((k) => (
                <div key={k} className="rounded-lg border border-line bg-content p-4">
                  <p className="text-sm text-muted">{repetitionInfo[k]?.label ?? "No earlier match"}</p>
                  <p className="mt-1 font-serif text-2xl font-semibold tabular-nums text-primary-deep">
                    {k === "OTHER" ? qs.filter((q) => !repetitionInfo[q.match_category]).length : (d.counts[k] ?? 0)}
                  </p>
                </div>
              ))}
            </div>

            <Card className="p-5">
              <h2 className="font-serif text-lg font-semibold text-primary-deep">Turn this paper into a private mock</h2>
              <div className="mt-4 grid gap-4 md:grid-cols-[1fr_200px_auto] md:items-end">
                <fieldset>
                  <legend className="mb-2 text-sm font-medium">Include</legend>
                  <div className="flex flex-wrap gap-1.5">
                    {groups.map(([k, label]) => (
                      <button
                        key={k}
                        type="button"
                        aria-pressed={include.includes(k)}
                        onClick={() => setInclude((s) => (s.includes(k) ? s.filter((x) => x !== k) : [...s, k]))}
                        className={`rounded-sm border px-2.5 py-1 text-sm ${include.includes(k) ? "border-primary bg-primary text-white" : "border-line bg-content hover:border-primary/60"}`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </fieldset>
                <Field label="Minutes" htmlFor="mins">
                  <input id="mins" type="number" min={1} max={300} value={minutes} onChange={(e) => setMinutes(Math.max(1, Math.min(300, Number(e.target.value) || 1)))} className={inputClass} />
                </Field>
                <Button onClick={build} busy={busy} disabled={!include.length}>
                  <Play className="size-4" aria-hidden /> Start mock
                </Button>
              </div>
              {error ? <div className="mt-4"><ErrorNotice error={error} /></div> : null}
            </Card>

            <Section title="Questions and their matches">
              {qs.length === 0 ? (
                <Empty title="No questions were recognised">Numbered questions such as “1.”, “Q2)” or “Question 3:” are detected.</Empty>
              ) : (
                <ol className="space-y-3">
                  {qs.map((q) => {
                    const info = repetitionInfo[q.match_category];
                    return (
                      <li key={q.id} className="rounded-lg border border-line bg-content p-4 sm:p-5">
                        <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
                          <span className="font-semibold text-primary-deep">Q{q.number}</span>
                          <span className="text-muted">page {q.page}</span>
                          {info ? <Badge tone={info.tone}>{info.label}</Badge> : <Badge>No earlier match</Badge>}
                          {q.has_key && <Badge tone="success">Answer key found</Badge>}
                          {q.shared_chapters.map((c) => <Badge key={c}>{c}</Badge>)}
                        </div>
                        <p className="prose-q text-base">{q.stem}</p>
                        {q.options.length > 0 && (
                          <ul className="mt-2 grid gap-1 text-sm sm:grid-cols-2">
                            {q.options.map((o) => <li key={o.key}><span className="font-semibold">({o.key})</span> {o.text}</li>)}
                          </ul>
                        )}
                        {q.match && info && (
                          <Link href={`/questions/${q.match.id}`} className="mt-3 block rounded-md border border-line bg-page/60 p-3 text-sm hover:border-primary">
                            <span className="text-muted">
                              Matches {q.match.paper_title ?? q.match.year} · similarity {num(q.match_score)}
                            </span>
                            <span className="mt-1 line-clamp-2 block">{q.match.stem}</span>
                          </Link>
                        )}
                      </li>
                    );
                  })}
                </ol>
              )}
            </Section>
          </>
        )}
      </Container>
    </>
  );
}
