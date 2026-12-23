"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, DemoBadge, ErrorNotice, Field, inputClass, Loading, Notice, Section, Table, Td, Th } from "@/components/ui";
import { date } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { SourceAdmin } from "@/lib/types";

const RIGHTS = [
  ["PUBLIC_DOMAIN_VERIFIED", "Public domain (verified)", true],
  ["OPEN_LICENSE_VERIFIED", "Open licence (verified)", true],
  ["OFFICIAL_PERMISSION_VERIFIED", "Official permission (verified)", true],
  ["COMMERCIAL_LICENSE_VERIFIED", "Commercial licence (verified)", true],
  ["ORIGINAL_CONTENT", "Original content", true],
  ["PERSONAL_PRIVATE_USE", "Personal private use", false],
  ["PRIVATE_PROCESSING_ONLY", "Private processing only", false],
  ["RIGHTS_UNKNOWN", "Rights unknown", false],
] as const;

const label = (r: string) => RIGHTS.find((x) => x[0] === r)?.[1] ?? r;
const publishable = (r: string) => RIGHTS.find((x) => x[0] === r)?.[2] ?? false;

export default function Page() {
  const { can, api } = useSession();
  const qc = useQueryClient();
  const sources = useApi<SourceAdmin[]>("/admin/sources", { auth: true, staleTime: 0 });
  const [editing, setEditing] = useState<SourceAdmin | null>(null);
  const [form, setForm] = useState(false);

  return (
    <div className="space-y-8">
      <Notice tone="info" title="Rights decide visibility">
        Questions are public only while their source has a verified, unexpired right to publish. Changing a source to a
        non-publishable status removes all of its questions from the bank, search and analytics at once.
      </Notice>
      {sources.isLoading && <Loading rows={3} />}
      {sources.error && <ErrorNotice error={sources.error} />}
      {sources.data && (
        <Table>
          <thead>
            <tr><Th>Source</Th><Th>Rights</Th><Th className="hidden md:table-cell">Licence</Th><Th className="text-right">Questions</Th><Th className="hidden sm:table-cell">Expires</Th>{can("ADMIN") && <Th />}</tr>
          </thead>
          <tbody>
            {sources.data.map((s) => (
              <tr key={s.id}>
                <Td>
                  <span className="font-medium">{s.name}</span> {s.is_demo && <DemoBadge />}
                  <span className="block text-xs text-muted">{s.owner}</span>
                </Td>
                <Td><Badge tone={publishable(s.rights_status) ? "success" : "warning"}>{label(s.rights_status)}</Badge></Td>
                <Td className="hidden text-muted md:table-cell">{s.licence ?? "—"}</Td>
                <Td className="text-right tabular-nums">{s.questions}</Td>
                <Td className="hidden text-muted sm:table-cell">{s.expires_at ? date(s.expires_at) : "No expiry"}</Td>
                {can("ADMIN") && <Td className="text-right"><Button size="sm" variant="ghost" onClick={() => { setEditing(s); setForm(true); }}>Edit</Button></Td>}
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {can("ADMIN") && (
        form ? (
          <SourceForm
            initial={editing}
            onDone={() => { setForm(false); setEditing(null); qc.invalidateQueries({ queryKey: ["/admin/sources"] }); }}
            onCancel={() => { setForm(false); setEditing(null); }}
            save={(body) => (editing ? api(`/admin/sources/${editing.id}`, { method: "PUT", body }) : api("/admin/sources", { body }))}
          />
        ) : (
          <Button variant="secondary" onClick={() => setForm(true)}>Add a source</Button>
        )
      )}
    </div>
  );
}

function SourceForm({ initial, save, onDone, onCancel }: { initial: SourceAdmin | null; save: (b: unknown) => Promise<unknown>; onDone: () => void; onCancel: () => void }) {
  const [f, setF] = useState({
    name: initial?.name ?? "",
    owner: initial?.owner ?? "",
    url: initial?.url ?? "",
    licence: initial?.licence ?? "",
    rights_status: initial?.rights_status ?? "RIGHTS_UNKNOWN",
    evidence: initial?.evidence ?? "",
    attribution: initial?.attribution ?? "",
    expires_at: initial?.expires_at?.slice(0, 10) ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <Section title={initial ? `Edit ${initial.name}` : "New source"}>
      <Card className="grid gap-4 p-5 md:grid-cols-2">
        <Field label="Name" htmlFor="s-name"><input id="s-name" value={f.name} onChange={set("name")} className={inputClass} /></Field>
        <Field label="Rights holder" htmlFor="s-owner"><input id="s-owner" value={f.owner} onChange={set("owner")} className={inputClass} /></Field>
        <Field label="Rights status" htmlFor="s-rights">
          <select id="s-rights" value={f.rights_status} onChange={set("rights_status")} className={inputClass}>
            {RIGHTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
        <Field label="Licence" htmlFor="s-lic"><input id="s-lic" value={f.licence} onChange={set("licence")} className={inputClass} /></Field>
        <Field label="URL" htmlFor="s-url"><input id="s-url" value={f.url} onChange={set("url")} className={inputClass} /></Field>
        <Field label="Permission expires" htmlFor="s-exp"><input id="s-exp" type="date" value={f.expires_at} onChange={set("expires_at")} className={inputClass} /></Field>
        <Field label="Attribution shown with questions" htmlFor="s-attr"><input id="s-attr" value={f.attribution} onChange={set("attribution")} className={inputClass} /></Field>
        <Field label="Evidence (where the permission is recorded)" htmlFor="s-ev"><textarea id="s-ev" rows={2} value={f.evidence} onChange={set("evidence")} className={inputClass} /></Field>
        {error ? <div className="md:col-span-2"><ErrorNotice error={error} /></div> : null}
        <div className="flex gap-2 md:col-span-2">
          <Button
            busy={busy}
            onClick={async () => {
              setBusy(true);
              setError(null);
              try {
                await save({ ...f, url: f.url || null, licence: f.licence || null, evidence: f.evidence || null, attribution: f.attribution || null, expires_at: f.expires_at ? `${f.expires_at}T23:59:59Z` : null });
                onDone();
              } catch (e) {
                setError(e);
                setBusy(false);
              }
            }}
          >
            Save source
          </Button>
          <Button variant="ghost" onClick={onCancel}>Cancel</Button>
        </div>
      </Card>
    </Section>
  );
}
