"use client";

import { Banner, Button, Checkbox, ErrorState, Skeleton } from "@examverse/ui";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { use, useState } from "react";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { Markdown } from "@/components/markdown";
import { RequireUser } from "@/components/require-user";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage } from "@/lib/api";

const LABEL: Record<string, { title: string; body: string }> = {
  ACCOUNT: { title: "Account", body: "Required. Lets your child sign in and use ExamVerse." },
  LEARNING_ANALYTICS: { title: "Learning analytics", body: "Optional. Shows your child their progress by topic." },
  EMAIL_UPDATES: { title: "Email updates", body: "Optional. Occasional emails about new features." },
};

function ConsentFlow({ token }: { token: string }) {
  const online = useOnline();
  const [grants, setGrants] = useState<Record<string, boolean>>({
    ACCOUNT: false,
    LEARNING_ANALYTICS: false,
    EMAIL_UPDATES: false,
  });
  const info = useQuery({
    queryKey: ["guardian-invite", token],
    queryFn: () => call(() => api.GET("/api/v1/consent/guardian/{token}", { params: { path: { token } } })),
    retry: false,
  });
  const verify = useMutation({
    mutationFn: () =>
      call(() =>
        api.POST("/api/v1/consent/guardian/{token}/verify", {
          params: { path: { token } },
          body: { method: "DEV_STUB" },
        }),
      ),
    onSuccess: () => void info.refetch(),
  });
  const decide = useMutation({
    mutationFn: (noticeId: string) =>
      call(() =>
        api.POST("/api/v1/consent/guardian/{token}/decision", {
          params: { path: { token } },
          body: {
            notice_id: noticeId,
            purposes: Object.entries(grants).map(([purpose, grant]) => ({ purpose: purpose as "ACCOUNT", grant })),
          },
        }),
      ),
  });

  if (decide.isSuccess) {
    const granted = decide.data.data.guardian_status === "CONSENT_GIVEN";
    return (
      <Banner
        tone={granted ? "success" : "info"}
        title={
          granted
            ? "Consent recorded. Your child can now use ExamVerse."
            : "Your decision is recorded. Your child's account stays blocked."
        }
      >
        <Link href="/guardian" className="text-primary underline underline-offset-4">
          Go to your guardian page
        </Link>
      </Banner>
    );
  }
  if (info.isPending) return <Skeleton className="h-48 w-full" />;
  if (info.isError)
    return (
      <ErrorState
        title="This invitation cannot be opened"
        message={errorMessage(info.error, "The link is invalid, expired or already answered.")}
        requestId={info.error instanceof ApiError ? info.error.problem.request_id : null}
      />
    );
  const d = info.data.data;
  const verified = d.status === "VERIFIED";
  return (
    <div className="flex flex-col gap-6">
      <Panel title="Step 1 · About this request">
        <p>
          A young person (initial <strong>{d.child_initial}</strong>) named you as their{" "}
          {d.relationship === "PARENT" ? "parent" : "legal guardian"}. Read the notice below before deciding.
        </p>
        <details className="mt-4 rounded-sm border border-border p-3">
          <summary className="cursor-pointer font-medium">
            Notice for parents and guardians (version {d.notice.version})
          </summary>
          <div className="mt-3" lang={d.notice.language}>
            <Markdown source={d.notice.body_markdown} />
          </div>
        </details>
      </Panel>
      <Panel title="Step 2 · Confirm you are an adult guardian">
        {verified ? (
          <Banner tone="success" title="Verification complete." />
        ) : d.verification_methods.length === 0 ? (
          <Banner tone="warning" title="Verification is not available yet.">
            The verification method for guardians is still being finalised. Please try again later.
          </Banner>
        ) : (
          <div className="flex flex-col gap-3">
            {d.verification_methods.includes("DEV_STUB") ? (
              <Banner tone="warning" title="Development verification">
                This environment uses a test check, not real age verification. It is never available in production.
              </Banner>
            ) : null}
            <FormError message={verify.error ? errorMessage(verify.error, "Verification failed.") : null} />
            <OfflineNotice />
            <Button
              onClick={() => verify.mutate()}
              loading={verify.isPending}
              disabled={!online}
              className="self-start"
            >
              Verify
            </Button>
          </div>
        )}
      </Panel>
      <Panel title="Step 3 · Your decision">
        <fieldset disabled={!verified} className="flex flex-col gap-4 disabled:opacity-60">
          <legend className="sr-only">Purposes you consent to</legend>
          {d.purposes.map((p) => (
            <Checkbox
              key={p}
              label={LABEL[p]?.title ?? p}
              description={LABEL[p]?.body}
              checked={grants[p] ?? false}
              onChange={(e) => setGrants((g) => ({ ...g, [p]: e.target.checked }))}
            />
          ))}
          {!grants.ACCOUNT ? (
            <p className="text-sm text-warning-text">Without account consent your child cannot use ExamVerse.</p>
          ) : null}
          <FormError message={decide.error ? errorMessage(decide.error, "Your decision could not be saved.") : null} />
          <Button
            onClick={() => decide.mutate(d.notice.id)}
            loading={decide.isPending}
            disabled={!online || !verified}
            className="self-start"
          >
            {grants.ACCOUNT ? "Give consent" : "Refuse consent"}
          </Button>
        </fieldset>
        {!verified ? <p className="mt-2 text-sm text-muted">Complete step 2 first.</p> : null}
      </Panel>
    </div>
  );
}

export default function GuardianConsentPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  return (
    <RequireUser roles={["GUARDIAN"]}>
      {() => (
        <PageContainer narrow lang="en">
          <PageTitle lead="You are answering as the guardian signed in to this account.">Consent request</PageTitle>
          <ConsentFlow token={token} />
        </PageContainer>
      )}
    </RequireUser>
  );
}
