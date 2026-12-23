"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { repetitionInfo } from "@/components/analytics";
import { Badge, Button, cx, Empty, ErrorNotice, Loading } from "@/components/ui";
import { num } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { LinkOut, Similar } from "@/lib/types";

const statuses = ["PROPOSED", "CONFIRMED", "REJECTED"] as const;

export default function Page() {
  const [status, setStatus] = useState<(typeof statuses)[number]>("PROPOSED");
  const path = `/admin/links?status=${status}&limit=100`;
  const links = useApi<LinkOut[]>(path, { auth: true, staleTime: 0 });
  return (
    <div className="space-y-5">
      <div role="tablist" aria-label="Link status" className="inline-flex gap-1 rounded-md border border-line bg-content p-1">
        {statuses.map((s) => (
          <button key={s} role="tab" aria-selected={status === s} onClick={() => setStatus(s)} className={cx("rounded-sm px-3 py-1.5 text-sm", status === s ? "bg-primary text-white" : "hover:bg-soft")}>
            {s.charAt(0) + s.slice(1).toLowerCase()}
          </button>
        ))}
      </div>
      {links.isLoading && <Loading rows={3} />}
      {links.error && <ErrorNotice error={links.error} />}
      {links.data?.length === 0 && <Empty title={`No ${status.toLowerCase()} links`} />}
      <ul className="space-y-4">
        {links.data?.map((l) => <LinkRow key={l.id} link={l} path={path} />)}
      </ul>
    </div>
  );
}

function LinkRow({ link, path }: { link: LinkOut; path: string }) {
  const { api } = useSession();
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const info = repetitionInfo[link.category];

  const decide = async (status: "CONFIRMED" | "REJECTED", category?: string) => {
    setBusy(status + (category ?? ""));
    setError(null);
    try {
      await api(`/admin/links/${link.id}`, { body: { status, category: category ?? null } });
      qc.invalidateQueries({ queryKey: [path] });
    } catch (e) {
      setError(e);
      setBusy(null);
    }
  };

  return (
    <li className="rounded-lg border border-line bg-content">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5 text-sm">
        <Badge tone={info?.tone ?? "neutral"}>{info?.label ?? link.category}</Badge>
        <span className="tabular-nums text-muted">score {num(link.score)}</span>
        <span className="text-muted">method: {link.method}</span>
        {link.status === "PROPOSED" && (
          <div className="ml-auto flex flex-wrap gap-1.5">
            <Button size="sm" onClick={() => decide("CONFIRMED")} busy={busy === "CONFIRMED"}>Confirm as {info?.label.toLowerCase() ?? link.category}</Button>
            {link.category !== "CONCEPT" && (
              <Button size="sm" variant="secondary" onClick={() => decide("CONFIRMED", "CONCEPT")} busy={busy === "CONFIRMEDCONCEPT"}>Same concept only</Button>
            )}
            <Button size="sm" variant="danger" onClick={() => decide("REJECTED")} busy={busy === "REJECTED"}>Not related</Button>
          </div>
        )}
      </div>
      <div className="grid gap-px bg-line md:grid-cols-2">
        <Side q={link.a} label="Earlier" />
        <Side q={link.b} label="Later" />
      </div>
      {error ? <div className="p-3"><ErrorNotice error={error} /></div> : null}
    </li>
  );
}

function Side({ q, label }: { q: Similar; label: string }) {
  return (
    <div className="bg-content p-4">
      <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-muted">{label} · {q.paper_title ?? q.year ?? "unassigned"}</p>
      <Link href={`/questions/${q.id}`} className="prose-q block text-[15px] hover:text-primary">{q.stem}</Link>
    </div>
  );
}
