"use client";

import { Banner, Button, ErrorState, Skeleton, StatusLabel } from "@examverse/ui";
import { useMutation, useQuery } from "@tanstack/react-query";

import { AdminShell } from "@/components/admin-shell";
import { Panel } from "@/components/forms";
import { api, ApiError, call, errorMessage } from "@/lib/api";

function Flags() {
  const q = useQuery({ queryKey: ["admin-flags"], queryFn: () => call(() => api.GET("/api/v1/admin/feature-flags")) });
  if (q.isPending) return <Skeleton className="h-24 w-full" />;
  if (q.isError)
    return (
      <ErrorState
        message={errorMessage(q.error, "Could not load flags.")}
        requestId={q.error instanceof ApiError ? q.error.problem.request_id : null}
        onRetry={() => void q.refetch()}
      />
    );
  return (
    <ul className="divide-y divide-border border-y border-border">
      {q.data.data.map((f) => (
        <li key={f.key} className="flex flex-col gap-1 py-3 md:flex-row md:items-center md:justify-between">
          <div>
            <code className="font-mono text-sm">{f.key}</code>
            <p className="text-sm text-muted">{f.description}</p>
          </div>
          <div className="flex items-center gap-2">
            <StatusLabel status={f.enabled ? "ok" : "neutral"}>{f.enabled ? "On" : "Off"}</StatusLabel>
            {f.protected ? <span className="text-sm text-muted">Super admin + legal reference to change</span> : null}
          </div>
        </li>
      ))}
    </ul>
  );
}

function ChainCheck() {
  const check = useMutation({ mutationFn: () => call(() => api.GET("/api/v1/audit/verify")) });
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">Recomputes the audit log hash chain to detect edited or deleted entries.</p>
      <Button variant="secondary" onClick={() => check.mutate()} loading={check.isPending} className="self-start">
        Check audit log integrity
      </Button>
      {check.isError ? <ErrorState message={errorMessage(check.error, "Check failed to run.")} /> : null}
      {check.data ? (
        check.data.data.ok ? (
          <Banner tone="success" title={`Chain intact: ${check.data.data.rows_checked} entries checked.`} />
        ) : (
          <Banner tone="error" title="Chain broken: the audit log was altered.">
            First bad entry: <code className="font-mono">{check.data.data.first_bad_row_id}</code>. Follow
            INCIDENT_RESPONSE.
          </Banner>
        )
      ) : null}
    </div>
  );
}

export default function AdminOverview() {
  return (
    <AdminShell title="Admin overview">
      {() => (
        <div className="grid gap-6 lg:grid-cols-2">
          <Panel title="Feature flags">
            <Flags />
          </Panel>
          <Panel title="Audit log integrity">
            <ChainCheck />
          </Panel>
        </div>
      )}
    </AdminShell>
  );
}
