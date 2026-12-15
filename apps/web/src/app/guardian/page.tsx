"use client";

import { Banner, Button, ConfirmDialog, StatusLabel } from "@examverse/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { QueryState } from "@/components/query-state";
import { RequireUser } from "@/components/require-user";
import { useOnline } from "@/components/shell";
import { api, call, errorMessage } from "@/lib/api";
import { guardianStatusLabel, purposeLabel } from "@/lib/labels";

// English-only until translated; rendered under lang="en" (WCAG 3.1.2).
const PURPOSES = ["ACCOUNT", "LEARNING_ANALYTICS", "EMAIL_UPDATES"] as const;
type Purpose = (typeof PURPOSES)[number];

const EFFECT: Record<Purpose, string> = {
  ACCOUNT:
    "Your child's account is restricted straight away and they are signed out on every device. They cannot use ExamVerse until consent is given again.",
  LEARNING_ANALYTICS: "We stop using your child's practice activity to build learning analytics.",
  EMAIL_UPDATES: "We stop sending your child email updates.",
};

interface Pending {
  child: string;
  childName: string;
  purpose: Purpose;
}

function statusTone(status: string): "ok" | "blocked" | "pending" {
  if (status === "CONSENT_GIVEN") return "ok";
  if (status === "REJECTED" || status === "CONSENT_WITHDRAWN") return "blocked";
  return "pending";
}

function Children() {
  const qc = useQueryClient();
  const online = useOnline();
  const [confirming, setConfirming] = useState<Pending | null>(null);
  const q = useQuery({
    queryKey: ["guardian-children"],
    queryFn: () => call(() => api.GET("/api/v1/consent/guardian/children")),
  });
  const withdraw = useMutation({
    mutationFn: (v: Pending) =>
      call(() => api.POST("/api/v1/consent/withdraw", { body: { purpose: v.purpose, child_user_id: v.child } })),
    onSuccess: () => {
      setConfirming(null);
      void qc.invalidateQueries({ queryKey: ["guardian-children"] });
    },
  });
  const rows = q.data?.data ?? [];
  return (
    <div className="flex flex-col gap-4">
      <QueryState
        q={q}
        empty={q.isSuccess && rows.length === 0}
        emptyTitle="No linked children yet"
        emptyBody="When your child sends you a consent request, open the link in the email while signed in to this account."
        errorFallback="The children linked to your account could not be loaded."
      />
      {withdraw.isSuccess ? <Banner tone="success" title={withdraw.data.data.effect} /> : null}
      {rows.length > 0 ? <OfflineNotice /> : null}
      {rows.map((c) => (
        <Panel key={c.guardian_id} title={c.child_display_name}>
          <StatusLabel status={statusTone(c.status)}>{guardianStatusLabel(c.status)}</StatusLabel>
          <ul className="mt-4 divide-y divide-border border-y border-border">
            {PURPOSES.map((purpose) => {
              const granted = c.consents[purpose] === true;
              return (
                <li key={purpose} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <span>
                    {purposeLabel(purpose)}: <strong>{granted ? "✓ given" : "✕ not given"}</strong>
                  </span>
                  {granted && c.status === "CONSENT_GIVEN" ? (
                    <Button
                      variant={purpose === "ACCOUNT" ? "danger" : "secondary"}
                      size="sm"
                      disabled={!online}
                      onClick={() => {
                        withdraw.reset();
                        setConfirming({ child: c.child_user_id, childName: c.child_display_name, purpose });
                      }}
                    >
                      Withdraw
                      <span className="sr-only">
                        {" "}
                        {purposeLabel(purpose)} consent for {c.child_display_name}
                      </span>
                    </Button>
                  ) : null}
                </li>
              );
            })}
          </ul>
          <p className="mt-2 text-sm text-muted">
            Withdrawing account consent restricts the account and signs your child out.
          </p>
        </Panel>
      ))}
      {confirming ? (
        <ConfirmDialog
          open
          onOpenChange={(open) => {
            if (!open && !withdraw.isPending) {
              setConfirming(null);
              withdraw.reset();
            }
          }}
          title={`Withdraw ${purposeLabel(confirming.purpose).toLowerCase()} consent for ${confirming.childName}?`}
          description={`${EFFECT[confirming.purpose]} The withdrawal is recorded and cannot be edited.`}
          confirmLabel="Withdraw consent"
          cancelLabel="Keep consent"
          tone={confirming.purpose === "ACCOUNT" ? "danger" : "primary"}
          pending={withdraw.isPending}
          pendingLabel="Withdrawing…"
          confirmBlockedReason={online ? null : "You are offline. Reconnect to do this."}
          error={withdraw.error ? errorMessage(withdraw.error, "Could not withdraw consent.") : null}
          onConfirm={() => withdraw.mutate(confirming)}
        />
      ) : null}
    </div>
  );
}

export default function GuardianHome() {
  return (
    <RequireUser roles={["GUARDIAN"]}>
      {() => (
        <PageContainer lang="en">
          <PageTitle lead="Manage consent for the children linked to your account.">Guardian</PageTitle>
          <Children />
        </PageContainer>
      )}
    </RequireUser>
  );
}
