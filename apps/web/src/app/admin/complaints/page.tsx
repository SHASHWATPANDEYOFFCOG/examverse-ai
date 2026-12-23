"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Gate } from "@/components/gate";
import { Badge, Button, Empty, ErrorNotice, inputClass, Loading } from "@/components/ui";
import { dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { Complaint } from "@/lib/types";

export default function Page() {
  return (
    <Gate role="ADMIN">
      <Complaints />
    </Gate>
  );
}

function Complaints() {
  const list = useApi<Complaint[]>("/admin/complaints", { auth: true, staleTime: 0 });
  if (list.isLoading) return <Loading rows={3} />;
  if (list.error) return <ErrorNotice error={list.error} />;
  if (!list.data?.length) return <Empty title="No copyright complaints">Notices filed through the public takedown form appear here.</Empty>;
  return <ul className="space-y-4">{list.data.map((c) => <Row key={c.id} c={c} />)}</ul>;
}

function Row({ c }: { c: Complaint }) {
  const { api } = useSession();
  const qc = useQueryClient();
  const [resolution, setResolution] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const overdue = c.status === "RECEIVED" && new Date(c.respond_by) < new Date();

  const decide = async (uphold: boolean) => {
    setBusy(uphold ? "up" : "dis");
    setError(null);
    try {
      await api(`/admin/complaints/${c.id}`, { body: { uphold, resolution } });
      qc.invalidateQueries({ queryKey: ["/admin/complaints"] });
    } catch (e) {
      setError(e);
      setBusy(null);
    }
  };

  return (
    <li className="rounded-lg border border-line bg-content p-5">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge tone={c.status === "RECEIVED" ? "warning" : c.status === "UPHELD" ? "error" : "neutral"}>{c.status.toLowerCase()}</Badge>
        {overdue && <Badge tone="error">Past response deadline</Badge>}
        <span className="text-muted">Received {dateTime(c.created_at)} · respond by {dateTime(c.respond_by)}</span>
      </div>
      <p className="mt-2 font-medium">{c.complainant_name} <span className="font-normal text-muted">&lt;{c.complainant_email}&gt;</span></p>
      <p className="mt-1 break-all text-sm text-primary">{c.content_url}</p>
      <p className="measure mt-2 text-sm">{c.description}</p>
      {c.question_id ? <p className="mt-1 text-xs text-muted">Linked question: {c.question_id}</p> : <p className="mt-1 text-xs text-muted">The link did not match a question.</p>}
      {c.resolution && <p className="mt-3 rounded-md bg-soft p-3 text-sm"><strong>Resolution:</strong> {c.resolution}</p>}
      {c.status === "RECEIVED" && (
        <div className="mt-4 space-y-2">
          <label htmlFor={`res-${c.id}`} className="block text-sm font-medium">Resolution sent to the complainant</label>
          <textarea id={`res-${c.id}`} rows={2} value={resolution} onChange={(e) => setResolution(e.target.value)} className={inputClass} />
          {error ? <ErrorNotice error={error} /> : null}
          <div className="flex gap-2">
            <Button variant="danger" onClick={() => decide(true)} busy={busy === "up"} disabled={resolution.trim().length < 3}>Uphold and remove content</Button>
            <Button variant="secondary" onClick={() => decide(false)} busy={busy === "dis"} disabled={resolution.trim().length < 3}>Dismiss</Button>
          </div>
        </div>
      )}
    </li>
  );
}
