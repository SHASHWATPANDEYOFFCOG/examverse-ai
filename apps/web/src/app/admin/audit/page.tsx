"use client";

import { Gate } from "@/components/gate";
import { ErrorNotice, Loading, Table, Td, Th } from "@/components/ui";
import { dateTime } from "@/lib/format";
import { useApi } from "@/lib/hooks";

interface Row { id: string; at: string; actor: string | null; action: string; entity: string; entity_id: string | null; detail: Record<string, unknown> | null }

export default function Page() {
  return (
    <Gate role="ADMIN">
      <Audit />
    </Gate>
  );
}

function Audit() {
  const rows = useApi<Row[]>("/admin/audit?limit=200", { auth: true, staleTime: 0 });
  if (rows.isLoading) return <Loading rows={4} />;
  if (rows.error) return <ErrorNotice error={rows.error} />;
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Append-only: the database rejects updates and deletes on this table.</p>
      <Table>
        <thead><tr><Th>When</Th><Th>Actor</Th><Th>Action</Th><Th className="hidden md:table-cell">Detail</Th></tr></thead>
        <tbody>
          {rows.data?.map((r) => (
            <tr key={r.id}>
              <Td className="whitespace-nowrap text-muted">{dateTime(r.at)}</Td>
              <Td className="break-all">{r.actor ?? <span className="text-muted">system</span>}</Td>
              <Td><code className="rounded bg-soft px-1.5 py-0.5 text-xs">{r.action}</code></Td>
              <Td className="hidden max-w-md truncate font-mono text-xs text-muted md:table-cell">{r.detail && Object.keys(r.detail).length ? JSON.stringify(r.detail) : ""}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
