"use client";

import { Button, EmptyState, ErrorState, Field, Input, Skeleton } from "@examverse/ui";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";

import { AdminShell } from "@/components/admin-shell";
import { Panel } from "@/components/forms";
import { api, ApiError, call, errorMessage } from "@/lib/api";

const fmt = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "medium" });

function Audit() {
  const [entityType, setEntityType] = useState("");
  const [filter, setFilter] = useState<string | null>(null);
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
        className="mb-4 flex flex-col gap-3 md:flex-row md:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setFilter(entityType.trim() || null);
        }}
      >
        <Field label="Entity type (for example user, session, guardian)">
          {({ id }) => <Input id={id} value={entityType} onChange={(e) => setEntityType(e.target.value)} />}
        </Field>
        <Button type="submit" variant="secondary">
          Filter
        </Button>
      </form>
      {q.isPending ? <Skeleton className="h-40 w-full" /> : null}
      {q.isError ? (
        <ErrorState
          message={errorMessage(q.error, "Could not load the audit log.")}
          requestId={q.error instanceof ApiError ? q.error.problem.request_id : null}
          onRetry={() => void q.refetch()}
        />
      ) : null}
      {q.isSuccess && rows.length === 0 ? <EmptyState title="No audit entries match" /> : null}
      {rows.length > 0 ? (
        <div className="overflow-x-auto">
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
                      <span className="block font-mono text-muted">{r.entity_id.slice(0, 8)}…</span>
                    ) : null}
                  </td>
                  <td className="py-2 pr-4">{r.actor_role ?? "—"}</td>
                  <td className="py-2 font-mono text-muted">{r.request_id?.slice(0, 8) ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {q.hasNextPage ? (
        <Button
          variant="secondary"
          className="mt-4"
          onClick={() => void q.fetchNextPage()}
          loading={q.isFetchingNextPage}
        >
          Load more
        </Button>
      ) : null}
    </Panel>
  );
}

export default function AdminAuditPage() {
  return <AdminShell title="Audit log">{() => <Audit />}</AdminShell>;
}
