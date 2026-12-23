"use client";

import { useQueryClient } from "@tanstack/react-query";
import { FileText, Lock, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import { Gate } from "@/components/gate";
import { Button, Card, Container, Empty, ErrorNotice, Field, inputClass, Loading, PageHeader, Section } from "@/components/ui";
import { bytes, dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { DocStatus } from "@/components/doc-status";
import type { DocumentOut, ExamSummary } from "@/lib/types";

export default function Page() {
  return (
    <Gate>
      <Uploads />
    </Gate>
  );
}

function Uploads() {
  const { api } = useSession();
  const qc = useQueryClient();
  const exams = useApi<ExamSummary[]>("/exams");
  const docs = useApi<DocumentOut[]>("/documents", {
    auth: true,
    refetchInterval: (q) => ((q.state.data ?? []).some((d) => d.status === "QUEUED" || d.status === "PROCESSING") ? 2000 : false),
  });
  const [examId, setExamId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const exam = examId || exams.data?.find((e) => e.published_questions > 0)?.id || "";

  const upload = async () => {
    if (!file || !exam) return;
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("exam_id", exam);
      fd.append("file", file);
      await api<DocumentOut>("/documents", { method: "POST", body: fd });
      setFile(null);
      if (input.current) input.current.value = "";
      qc.invalidateQueries({ queryKey: ["/documents"] });
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (d: DocumentOut) => {
    if (!confirm(`Delete “${d.filename}” and any private questions made from it?`)) return;
    await api(`/documents/${d.id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["/documents"] });
  };

  return (
    <>
      <PageHeader
        title="Analyse your own paper"
        description="Upload a question paper you own. ExamVerse reads it, finds the same or similar questions in previous years, and can turn it into a private timed mock."
      />
      <Container className="grid gap-8 lg:grid-cols-[1fr_1.3fr]">
        <Section title="Upload">
          <Card className="space-y-4 p-5">
            <Field label="Exam it belongs to" htmlFor="exam">
              <select id="exam" value={exam} onChange={(e) => setExamId(e.target.value)} className={inputClass}>
                {exams.data?.map((e) => (
                  <option key={e.id} value={e.id}>{e.name}</option>
                ))}
              </select>
            </Field>
            <div
              onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => { e.preventDefault(); setDrag(false); if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]); }}
              className={`rounded-md border-2 border-dashed p-6 text-center transition-colors ${drag ? "border-primary bg-primary-soft/50" : "border-line"}`}
            >
              <Upload className="mx-auto size-6 text-muted" aria-hidden />
              <p className="mt-2 text-sm">
                Drag a PDF or text file here, or{" "}
                <label htmlFor="file" className="cursor-pointer font-medium text-primary underline">choose a file</label>
              </p>
              <input id="file" ref={input} type="file" accept=".pdf,.txt,application/pdf,text/plain" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              <p className="mt-1 text-xs text-muted">Up to 10 MB. Scanned images without text cannot be read.</p>
              {file && <p className="mt-3 text-sm font-medium">{file.name} · {bytes(file.size)}</p>}
            </div>
            {error ? <ErrorNotice error={error} /> : null}
            <Button onClick={upload} busy={busy} disabled={!file || !exam} className="w-full">Upload and analyse</Button>
            <p className="flex items-start gap-2 text-xs text-muted">
              <Lock className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              Your file stays private to your account. It is never published, shared or used to train a model, and you can delete it at any time.
            </p>
          </Card>
        </Section>
        <Section title="Your papers">
          {docs.isLoading && <Loading rows={3} />}
          {docs.error && <ErrorNotice error={docs.error} />}
          {docs.data?.length === 0 && <Empty title="No papers uploaded yet">Upload a paper to see which of its questions appeared in earlier years.</Empty>}
          <ul className="space-y-2">
            {docs.data?.map((d) => (
              <li key={d.id} className="flex items-center gap-3 rounded-lg border border-line bg-content p-4">
                <FileText className="size-5 shrink-0 text-muted" aria-hidden />
                <div className="min-w-0 flex-1">
                  <Link href={`/uploads/${d.id}`} className="block truncate font-medium text-primary-deep hover:underline">{d.filename}</Link>
                  <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
                    <DocStatus status={d.status} />
                    <span>{bytes(d.size_bytes)}</span>
                    {d.pages ? <span>{d.pages} page{d.pages === 1 ? "" : "s"}</span> : null}
                    <span>{dateTime(d.created_at)}</span>
                    {d.status === "DONE" && <span>{Object.values(d.counts).reduce((a, b) => a + b, 0)} questions found</span>}
                  </p>
                </div>
                <Button variant="ghost" size="sm" onClick={() => remove(d)} aria-label={`Delete ${d.filename}`}>
                  <Trash2 className="size-4" />
                </Button>
              </li>
            ))}
          </ul>
        </Section>
      </Container>
    </>
  );
}
