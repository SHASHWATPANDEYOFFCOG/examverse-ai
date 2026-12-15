"use client";

import { Button, Field, Input, SubmitButton } from "@examverse/ui";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";

import { AdminShell } from "@/components/admin-shell";
import { OfflineNotice, Panel } from "@/components/forms";
import { QueryState } from "@/components/query-state";
import { useOnline } from "@/components/shell";
import { TableRegion } from "@/components/table-region";
import { api, call } from "@/lib/api";

const fmt = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "medium" });

function Audit() {
  const [entityType, setEntityType] = useState("");
  const [filter, setFilter] = useState<string | null>(null);
  const online = useOnline();
  const q = useInfiniteQuery({
    queryKey: ["audit", filter],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      call(() =>
        api.GET("/api/v1/audit", {
          params: {
            query: {
              limit: 50,
              ...(pageParam ? { cursor: pageParam } : {}),
              ...(filter ? { entity_type: filter } : {}),
            },
          },
        }),
      ),
    getNextPageParam: (last) => (last.meta.has_more ? (last.meta.next_cursor ?? null) : null),
  });
  const rows = q.data?.pages.flatMap((p) => p.data) ?? [];
  return (
    <Panel>
      <form
        method="post"
        className="mb-4 flex flex-col gap-3 md:flex-row md:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setFilter(entityType.trim() || null);
        }}
      >
        <div className="md:flex-1">
          <Field label="Entity type (for example user, session, guardian)">
            {({ id }) => <Input id={id} value={entityType} onChange={(e) => setEntityType(e.target.value)} />}
          </Field>
        </div>
        <SubmitButton variant="secondary">Filter</SubmitButton>
      </form>
      <QueryState
        q={q}
        empty={q.isSuccess && rows.length === 0}
        emptyTitle="No audit entries match"
        errorFallback="Could not load the audit log."
        skeletonClassName="h-40 w-full"
      />
      {rows.length > 0 ? (
        <TableRegion label="Audit log entries">
          <table className="w-full text-left text-sm tabular-nums">
            <caption className="sr-only">Audit log, newest first. Read-only.</caption>
            <thead className="border-b border-border">
              <tr>
                <th scope="col" className="py-2 pr-4 font-medium">
                  #
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  When
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Action
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Entity
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Actor
                </th>
                <th scope="col" className="py-2 font-medium">
                  Request
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rows.map((r) => (
                <tr key={r.id} className="align-top">
                  <td className="py-2 pr-4">{r.seq}</td>
                  <td className="whitespace-nowrap py-2 pr-4">{fmt.format(new Date(r.occurred_at))}</td>
                  <td className="py-2 pr-4 font-mono">{r.action}</td>
                  <td className="py-2 pr-4">
                    {r.entity_type}
                    {r.entity_id ? (
                      <span className="block font-mono text-muted" title={r.entity_id}>
                        {r.entity_id.slice(0, 8)}…
                      </span>
                    ) : null}
                  </td>
                  <td className="py-2 pr-4">{r.actor_role ?? "—"}</td>
                  <td className="py-2 font-mono text-muted" title={r.request_id ?? undefined}>
                    {r.request_id?.slice(0, 8) ?? "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableRegion>
      ) : null}
      {q.hasNextPage ? (
        <div className="mt-4 flex flex-col gap-2">
          <Button
            variant="secondary"
            className="self-start"
            onClick={() => void q.fetchNextPage()}
            loading={q.isFetchingNextPage}
            disabled={!online}
          >
            Load more
          </Button>
          <OfflineNotice />
        </div>
      ) : null}
    </Panel>
  );
}

export default function AdminAuditPage() {
  return <AdminShell title="Audit log">{() => <Audit />}</AdminShell>;
}
