"use client";

import { Banner, Button, EmptyState, ErrorState, Skeleton, StatusLabel } from "@examverse/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { FormError, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { RequireUser } from "@/components/require-user";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage } from "@/lib/api";

const PURPOSE_LABEL: Record<string, string> = {
  ACCOUNT: "Account (required to use ExamVerse)",
  LEARNING_ANALYTICS: "Learning analytics",
  EMAIL_UPDATES: "Email updates",
};

function Children() {
  const qc = useQueryClient();
  const online = useOnline();
  const q = useQuery({
    queryKey: ["guardian-children"],
    queryFn: () => call(() => api.GET("/api/v1/consent/guardian/children")),
  });
  const withdraw = useMutation({
    mutationFn: (v: { child: string; purpose: "ACCOUNT" | "LEARNING_ANALYTICS" | "EMAIL_UPDATES" }) =>
      call(() => api.POST("/api/v1/consent/withdraw", { body: { purpose: v.purpose, child_user_id: v.child } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["guardian-children"] }),
  });
  if (q.isPending) return <Skeleton className="h-32 w-full" />;
  if (q.isError)
    return (
      <ErrorState
        message={errorMessage(q.error, "Could not load.")}
        requestId={q.error instanceof ApiError ? q.error.problem.request_id : null}
        onRetry={() => void q.refetch()}
      />
    );
  if (q.data.data.length === 0)
    return (
      <EmptyState title="No linked children yet">
        When your child sends you a consent request, open the link in the email while signed in to this account.
      </EmptyState>
    );
  return (
    <div className="flex flex-col gap-4">
      <FormError message={withdraw.error ? errorMessage(withdraw.error, "Could not withdraw consent.") : null} />
      {withdraw.isSuccess ? <Banner tone="success" title={withdraw.data.data.effect} /> : null}
      {q.data.data.map((c) => (
        <Panel key={c.guardian_id} title={c.child_display_name}>
          <StatusLabel
            status={
              c.status === "CONSENT_GIVEN"
                ? "ok"
                : c.status === "REJECTED" || c.status === "CONSENT_WITHDRAWN"
                  ? "blocked"
                  : "pending"
            }
          >
            {c.status.replaceAll("_", " ").toLowerCase()}
          </StatusLabel>
          <ul className="mt-4 divide-y divide-border border-y border-border">
            {Object.entries(PURPOSE_LABEL).map(([purpose, label]) => {
              const granted = c.consents[purpose] === true;
              return (
                <li key={purpose} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <span>
                    {label}: <strong>{granted ? "✓ given" : "✕ not given"}</strong>
                  </span>
                  {granted && c.status === "CONSENT_GIVEN" ? (
                    <Button
                      variant={purpose === "ACCOUNT" ? "danger" : "secondary"}
                      size="sm"
                      disabled={!online || withdraw.isPending}
                      onClick={() => withdraw.mutate({ child: c.child_user_id, purpose: purpose as "ACCOUNT" })}
                    >
                      Withdraw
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
    </div>
  );
}

export default function GuardianHome() {
  return (
    <RequireUser roles={["GUARDIAN"]}>
      {() => (
        <PageContainer>
          <PageTitle lead="Manage consent for the children linked to your account.">Guardian</PageTitle>
          <Children />
        </PageContainer>
      )}
    </RequireUser>
  );
}
