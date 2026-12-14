"use client";

import { Banner, Button, EmptyState, ErrorState, Field, Input, Select, Skeleton } from "@examverse/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { RequireUser } from "@/components/require-user";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage } from "@/lib/api";
import type { Me } from "@/lib/session";

const dateFmt = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });
const fmt = (iso: string) => dateFmt.format(new Date(iso));

function QueryState({
  q,
  empty,
}: {
  q: { isPending: boolean; isError: boolean; error: unknown; refetch: () => unknown };
  empty?: boolean;
}) {
  if (q.isPending) return <Skeleton className="h-20 w-full" />;
  if (q.isError) {
    if (q.error instanceof ApiError && q.error.status === 403)
      return (
        <Banner tone="info" title="Not available for your account yet.">
          {q.error.problem.detail}
        </Banner>
      );
    return (
      <ErrorState
        message={errorMessage(q.error, "This section could not be loaded.")}
        requestId={q.error instanceof ApiError ? q.error.problem.request_id : null}
        onRetry={() => void q.refetch()}
      />
    );
  }
  if (empty) return <EmptyState title="Nothing here yet" />;
  return null;
}

function Consents({ me }: { me: Me }) {
  const qc = useQueryClient();
  const online = useOnline();
  const q = useQuery({ queryKey: ["consent-records"], queryFn: () => call(() => api.GET("/api/v1/consent/records")) });
  const withdraw = useMutation({
    mutationFn: (purpose: "EMAIL_UPDATES" | "LEARNING_ANALYTICS") =>
      call(() => api.POST("/api/v1/consent/withdraw", { body: { purpose } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["consent-records"] }),
  });
  const rows = q.data?.data ?? [];
  return (
    <Panel title="Consent history">
      <p className="mb-4 text-sm text-muted">
        Every consent you or your guardian gave or withdrew is recorded here. Records cannot be edited, only added to.
      </p>
      <QueryState q={q} empty={q.isSuccess && rows.length === 0} />
      {rows.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm tabular-nums">
            <caption className="sr-only">Consent records, newest first</caption>
            <thead className="border-b border-border">
              <tr>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Date
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Purpose
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Action
                </th>
                <th scope="col" className="py-2 font-medium">
                  How
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="py-2 pr-4">{fmt(r.created_at)}</td>
                  <td className="py-2 pr-4">{r.purpose.replaceAll("_", " ").toLowerCase()}</td>
                  <td className="py-2 pr-4">{r.action === "GRANT" ? "✓ Given" : "✕ Withdrawn"}</td>
                  <td className="py-2">{r.method.replaceAll("_", " ").toLowerCase()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {me.user.age_band === "ADULT" ? (
        <div className="mt-4 flex flex-col gap-2">
          <p className="text-sm">Withdraw optional uses at any time. Withdrawing takes effect immediately.</p>
          <FormError message={withdraw.error ? errorMessage(withdraw.error, "Could not withdraw.") : null} />
          {withdraw.isSuccess ? <Banner tone="success" title={withdraw.data.data.effect} /> : null}
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={!online || withdraw.isPending}
              onClick={() => withdraw.mutate("EMAIL_UPDATES")}
            >
              Stop email updates
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!online || withdraw.isPending}
              onClick={() => withdraw.mutate("LEARNING_ANALYTICS")}
            >
              Stop learning analytics
            </Button>
          </div>
          <OfflineNotice />
        </div>
      ) : (
        <p className="mt-4 text-sm text-muted">Your parent or guardian manages consent for your account.</p>
      )}
    </Panel>
  );
}

function Sessions() {
  const qc = useQueryClient();
  const online = useOnline();
  const [password, setPassword] = useState("");
  const q = useQuery({
    queryKey: ["sessions"],
    queryFn: () => call(() => api.GET("/api/v1/users/me/sessions")),
    retry: false,
  });
  const revokeOthers = useMutation({
    mutationFn: () => call(() => api.POST("/api/v1/users/me/sessions/revoke-others", { body: { password } })),
    onSuccess: () => {
      setPassword("");
      void qc.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const rows = q.data?.data ?? [];
  return (
    <Panel title="Where you are signed in">
      <QueryState q={q} />
      {rows.length > 0 ? (
        <ul className="divide-y divide-border border-y border-border">
          {rows.map((s) => (
            <li key={s.id} className="flex flex-col gap-0.5 py-3">
              <span className="font-medium">
                {s.user_agent_summary ?? "Unknown device"}{" "}
                {s.current ? <span className="text-success">● this device</span> : null}
              </span>
              <span className="text-sm text-muted">
                Signed in {fmt(s.created_at)} · last active {fmt(s.rotated_at)}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      {rows.length > 1 ? (
        <form
          className="mt-4 flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            revokeOthers.mutate();
          }}
        >
          <Field label="Confirm your password to sign out other devices">
            {({ id, describedBy }) => (
              <Input
                id={id}
                aria-describedby={describedBy}
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            )}
          </Field>
          <FormError
            message={revokeOthers.error ? errorMessage(revokeOthers.error, "Could not sign out other devices.") : null}
          />
          {revokeOthers.isSuccess ? (
            <Banner tone="success" title={`Signed out ${revokeOthers.data.data.revoked} other device(s).`} />
          ) : null}
          <Button
            type="submit"
            variant="secondary"
            disabled={!online || !password}
            loading={revokeOthers.isPending}
            className="self-start"
          >
            Sign out other devices
          </Button>
        </form>
      ) : null}
    </Panel>
  );
}

const REQUEST_TYPES = [
  ["ACCESS", "Get a copy of my data"],
  ["CORRECTION", "Correct my data"],
  ["ERASURE", "Delete my account and data"],
  ["GRIEVANCE", "Raise a grievance"],
] as const;

function PrivacyRequests() {
  const qc = useQueryClient();
  const online = useOnline();
  const [type, setType] = useState<(typeof REQUEST_TYPES)[number][0]>("ACCESS");
  const [details, setDetails] = useState("");
  const q = useQuery({ queryKey: ["dsr"], queryFn: () => call(() => api.GET("/api/v1/users/me/privacy-requests")) });
  const create = useMutation({
    mutationFn: () =>
      call(() =>
        api.POST("/api/v1/users/me/privacy-requests", { body: { request_type: type, details: details || null } }),
      ),
    onSuccess: () => {
      setDetails("");
      void qc.invalidateQueries({ queryKey: ["dsr"] });
    },
  });
  const rows = q.data?.data ?? [];
  return (
    <Panel title="Privacy requests">
      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <Field label="What do you need?">
          {({ id }) => (
            <Select id={id} value={type} onChange={(e) => setType(e.target.value as typeof type)}>
              {REQUEST_TYPES.map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Details (optional)">
          {({ id }) => <Input id={id} value={details} maxLength={4000} onChange={(e) => setDetails(e.target.value)} />}
        </Field>
        <FormError message={create.error ? errorMessage(create.error, "The request could not be sent.") : null} />
        {create.isSuccess ? (
          <Banner tone="success" title="Request received.">
            We will respond by {fmt(create.data.data.due_at)}.
          </Banner>
        ) : null}
        <OfflineNotice />
        <Button type="submit" variant="secondary" loading={create.isPending} disabled={!online} className="self-start">
          Send request
        </Button>
      </form>
      <h3 className="mb-2 mt-6 font-semibold">Your requests</h3>
      <QueryState q={q} empty={q.isSuccess && rows.length === 0} />
      {rows.length > 0 ? (
        <ul className="divide-y divide-border border-y border-border text-sm">
          {rows.map((r) => (
            <li key={r.id} className="flex flex-wrap justify-between gap-2 py-2">
              <span>{r.request_type.replaceAll("_", " ").toLowerCase()}</span>
              <span className="text-muted">
                {r.status.toLowerCase()} · due {fmt(r.due_at)}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </Panel>
  );
}

export default function PrivacyDashboardPage() {
  return (
    <RequireUser>
      {(me) => (
        <PageContainer>
          <PageTitle lead="See and control how your data is used.">Privacy and data</PageTitle>
          <div className="grid gap-6 lg:grid-cols-2">
            <Consents me={me} />
            <div className="flex flex-col gap-6">
              <Sessions />
              <PrivacyRequests />
            </div>
          </div>
        </PageContainer>
      )}
    </RequireUser>
  );
}
