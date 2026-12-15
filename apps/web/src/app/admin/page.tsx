"use client";

import { Banner, Button, ErrorState, StatusLabel } from "@examverse/ui";
import { useMutation, useQuery } from "@tanstack/react-query";

import { AdminShell } from "@/components/admin-shell";
import { OfflineNotice, Panel } from "@/components/forms";
import { QueryState } from "@/components/query-state";
import { useOnline } from "@/components/shell";
import { api, call, errorMessage } from "@/lib/api";

function Flags() {
  const q = useQuery({ queryKey: ["admin-flags"], queryFn: () => call(() => api.GET("/api/v1/admin/feature-flags")) });
  if (!q.isSuccess) return <QueryState q={q} errorFallback="Could not load flags." skeletonClassName="h-24 w-full" />;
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
  const online = useOnline();
  const check = useMutation({ mutationFn: () => call(() => api.GET("/api/v1/audit/verify")) });
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">Recomputes the audit log hash chain to detect edited or deleted entries.</p>
      <Button
        variant="secondary"
        onClick={() => check.mutate()}
        loading={check.isPending}
        disabled={!online}
        className="self-start"
      >
        Check audit log integrity
      </Button>
      <OfflineNotice />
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
