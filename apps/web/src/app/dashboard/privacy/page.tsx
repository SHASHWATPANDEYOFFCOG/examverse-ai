"use client";

import { Banner, Button, ConfirmDialog, Field, Input, Select, StatusLabel, SubmitButton } from "@examverse/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { QueryState } from "@/components/query-state";
import { RequireUser } from "@/components/require-user";
import { useOnline } from "@/components/shell";
import { TableRegion } from "@/components/table-region";
import { api, call, errorMessage } from "@/lib/api";
import { consentMethodLabel, purposeLabel, requestStatusLabel, requestTypeLabel } from "@/lib/labels";
import type { Me } from "@/lib/session";

// This page is English-only until its strings are translated; it renders under lang="en" (WCAG 3.1.2).
const dateFmt = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });
const fmt = (iso: string) => dateFmt.format(new Date(iso));

const OPTIONAL = [
  { purpose: "EMAIL_UPDATES", stop: "Stop email updates", effect: "We stop sending you email updates." },
  {
    purpose: "LEARNING_ANALYTICS",
    stop: "Stop learning analytics",
    effect: "We stop using your practice activity to build your learning analytics.",
  },
] as const;
type Optional = (typeof OPTIONAL)[number];

function Consents({ me }: { me: Me }) {
  const qc = useQueryClient();
  const online = useOnline();
  const [confirming, setConfirming] = useState<Optional | null>(null);
  const q = useQuery({ queryKey: ["consent-records"], queryFn: () => call(() => api.GET("/api/v1/consent/records")) });
  const withdraw = useMutation({
    mutationFn: (purpose: Optional["purpose"]) =>
      call(() => api.POST("/api/v1/consent/withdraw", { body: { purpose } })),
    onSuccess: () => {
      setConfirming(null);
      void qc.invalidateQueries({ queryKey: ["consent-records"] });
    },
  });
  const rows = (q.data?.data ?? []).filter((r) => r.data_principal_user_id === me.user.id);
  // Records are newest first, so the first one per purpose is its current state.
  const current = new Map<string, boolean>();
  for (const r of rows) if (!current.has(r.purpose)) current.set(r.purpose, r.action === "GRANT");

  return (
    <Panel title="Consent history">
      <p className="mb-4 text-sm text-muted">
        Every consent you or your guardian gave or withdrew is recorded here. Records cannot be edited, only added to.
      </p>
      <QueryState
        q={q}
        empty={q.isSuccess && rows.length === 0}
        emptyTitle="No consent records yet"
        errorFallback="Your consent history could not be loaded."
      />
      {rows.length > 0 ? (
        <TableRegion label="Consent records">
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
                  <td className="py-2 pr-4">{purposeLabel(r.purpose)}</td>
                  <td className="py-2 pr-4">{r.action === "GRANT" ? "✓ Given" : "✕ Withdrawn"}</td>
                  <td className="py-2">{consentMethodLabel(r.method)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableRegion>
      ) : null}
      {me.user.age_band === "ADULT" && q.isSuccess ? (
        <div className="mt-4 flex flex-col gap-3">
          <h3 className="font-semibold">Optional uses</h3>
          <ul className="divide-y divide-border border-y border-border">
            {OPTIONAL.map((o) => {
              const given = current.get(o.purpose) === true;
              return (
                <li key={o.purpose} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <span className="flex flex-wrap items-center gap-2">
                    {purposeLabel(o.purpose)}
                    <StatusLabel status={given ? "ok" : "neutral"}>{given ? "Given" : "Not given"}</StatusLabel>
                  </span>
                  {given ? (
                    <Button variant="secondary" size="sm" disabled={!online} onClick={() => setConfirming(o)}>
                      {o.stop}
                    </Button>
                  ) : null}
                </li>
              );
            })}
          </ul>
          {withdraw.isSuccess ? <Banner tone="success" title={withdraw.data.data.effect} /> : null}
          <OfflineNotice />
        </div>
      ) : null}
      {me.user.age_band !== "ADULT" ? (
        <p className="mt-4 text-sm text-muted">Your parent or guardian manages consent for your account.</p>
      ) : null}
      {confirming ? (
        <ConfirmDialog
          open
          onOpenChange={(open) => {
            if (!open && !withdraw.isPending) {
              setConfirming(null);
              withdraw.reset();
            }
          }}
          title={`${confirming.stop}?`}
          description={`${confirming.effect} It takes effect immediately.`}
          confirmLabel={confirming.stop}
          cancelLabel="Keep it"
          pending={withdraw.isPending}
          pendingLabel="Saving…"
          confirmBlockedReason={online ? null : "You are offline. Reconnect to do this."}
          error={withdraw.error ? errorMessage(withdraw.error, "Could not withdraw.") : null}
          onConfirm={() => withdraw.mutate(confirming.purpose)}
        />
      ) : null}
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
      <QueryState q={q} errorFallback="Your sessions could not be loaded." />
      {rows.length > 0 ? (
        <ul className="divide-y divide-border border-y border-border">
          {rows.map((s) => (
            <li key={s.id} className="flex flex-col gap-1 py-3">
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
          method="post"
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
          <OfflineNotice />
          <SubmitButton
            variant="secondary"
            disabled={!online || !password}
            loading={revokeOthers.isPending}
            className="self-start"
          >
            Sign out other devices
          </SubmitButton>
        </form>
      ) : null}
    </Panel>
  );
}

const REQUEST_TYPES = ["ACCESS", "CORRECTION", "ERASURE", "GRIEVANCE"] as const;
type RequestType = (typeof REQUEST_TYPES)[number];
const REQUEST_LABEL: Record<RequestType, string> = {
  ACCESS: "Get a copy of my data",
  CORRECTION: "Correct my data",
  ERASURE: "Delete my account and data",
  GRIEVANCE: "Raise a grievance",
};

function PrivacyRequests() {
  const qc = useQueryClient();
  const online = useOnline();
  const [type, setType] = useState<RequestType>("ACCESS");
  const [details, setDetails] = useState("");
  const [confirmErasure, setConfirmErasure] = useState(false);
  // One key per attempt: a retried click or a flaky network cannot file the same request twice.
  const [attemptKey, setAttemptKey] = useState(() => crypto.randomUUID());
  const q = useQuery({ queryKey: ["dsr"], queryFn: () => call(() => api.GET("/api/v1/users/me/privacy-requests")) });
  const create = useMutation({
    mutationFn: () =>
      call(() =>
        api.POST("/api/v1/users/me/privacy-requests", {
          body: { request_type: type, details: details || null },
          headers: { "Idempotency-Key": attemptKey },
        }),
      ),
    onSuccess: () => {
      setDetails("");
      setConfirmErasure(false);
      setAttemptKey(crypto.randomUUID());
      void qc.invalidateQueries({ queryKey: ["dsr"] });
    },
  });
  const rows = q.data?.data ?? [];
  return (
    <Panel title="Privacy requests">
      <form
        method="post"
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (type === "ERASURE") setConfirmErasure(true);
          else create.mutate();
        }}
      >
        <Field label="What do you need?">
          {({ id }) => (
            <Select
              id={id}
              value={type}
              onChange={(e) => {
                setType(e.target.value as RequestType);
                setAttemptKey(crypto.randomUUID()); // a different request is a different attempt
              }}
            >
              {REQUEST_TYPES.map((v) => (
                <option key={v} value={v}>
                  {REQUEST_LABEL[v]}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Details (optional)">
          {({ id }) => (
            <Input
              id={id}
              value={details}
              maxLength={4000}
              onChange={(e) => {
                setDetails(e.target.value);
                setAttemptKey(crypto.randomUUID());
              }}
            />
          )}
        </Field>
        {!confirmErasure ? (
          <FormError message={create.error ? errorMessage(create.error, "The request could not be sent.") : null} />
        ) : null}
        {create.isSuccess ? (
          <Banner tone="success" title="Request received.">
            We will respond by {fmt(create.data.data.due_at)}.
          </Banner>
        ) : null}
        <OfflineNotice />
        <SubmitButton variant="secondary" loading={create.isPending} disabled={!online} className="self-start">
          Send request
        </SubmitButton>
      </form>
      {confirmErasure ? (
        <ConfirmDialog
          open
          onOpenChange={(open) => {
            if (!open && !create.isPending) {
              setConfirmErasure(false);
              create.reset();
            }
          }}
          title="Ask us to delete your account and data?"
          description={
            <>
              <p>
                This records a request to delete your account and personal data. Staff confirm that the request is
                yours, then carry it out within the time the law allows. Once carried out, it cannot be undone.
              </p>
              <p className="mt-2">Records the law requires us to keep are kept only for their retention period.</p>
            </>
          }
          confirmLabel="Send deletion request"
          cancelLabel="Cancel"
          pending={create.isPending}
          pendingLabel="Sending…"
          confirmBlockedReason={online ? null : "You are offline. Reconnect to do this."}
          error={create.error ? errorMessage(create.error, "The request could not be sent.") : null}
          onConfirm={() => create.mutate()}
        />
      ) : null}
      <h3 className="mb-2 mt-6 font-semibold">Your requests</h3>
      <QueryState
        q={q}
        empty={q.isSuccess && rows.length === 0}
        emptyTitle="You have not made any requests"
        errorFallback="Your requests could not be loaded."
      />
      {rows.length > 0 ? (
        <ul className="divide-y divide-border border-y border-border text-sm">
          {rows.map((r) => (
            <li key={r.id} className="flex flex-wrap justify-between gap-2 py-2">
              <span>{requestTypeLabel(r.request_type)}</span>
              <span className="text-muted">
                {requestStatusLabel(r.status)} · due {fmt(r.due_at)}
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
        <PageContainer lang="en">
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
