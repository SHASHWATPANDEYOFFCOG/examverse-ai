"use client";

import { Banner, EmptyState, Field, Input, Select, StatusLabel, SubmitButton } from "@examverse/ui";
import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { RequireUser } from "@/components/require-user";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage } from "@/lib/api";
import { useFieldError, useT } from "@/lib/i18n-client";
import type { MessageKey } from "@/lib/messages";
import type { Me } from "@/lib/session";

const inviteSchema = z.object({
  contact_email: z.string().trim().email("Enter a valid email address."),
  relationship: z.enum(["PARENT", "LEGAL_GUARDIAN"]),
});

function GuardianInvite() {
  const t = useT();
  const fe = useFieldError();
  const online = useOnline();
  const [sent, setSent] = useState(false);
  const [formError, setFormError] = useState<{ message: string; requestId?: string | null } | null>(null);
  const { register, handleSubmit, formState } = useForm<z.infer<typeof inviteSchema>>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { relationship: "PARENT" },
  });
  const onSubmit = handleSubmit(async (v) => {
    setFormError(null);
    try {
      await call(() => api.POST("/api/v1/consent/guardian-invites", { body: v }));
      setSent(true);
    } catch (err) {
      setFormError({
        message: errorMessage(err, "The request could not be sent."),
        requestId: err instanceof ApiError ? err.problem.request_id : null,
      });
    }
  });
  if (sent) return <Banner tone="success" title={t("guardian.invite.sent")} />;
  return (
    <Panel title={t("guardian.invite.title")}>
      <form method="post" onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        <FormError message={formError?.message ?? null} requestId={formError?.requestId} />
        <Field label={t("guardian.invite.email")} error={fe(formState.errors.contact_email?.message)}>
          {({ id, describedBy, invalid }) => (
            <Input
              id={id}
              type="email"
              aria-describedby={describedBy}
              aria-invalid={invalid}
              {...register("contact_email")}
            />
          )}
        </Field>
        <Field label={t("guardian.invite.relationship")}>
          {({ id }) => (
            <Select id={id} {...register("relationship")}>
              <option value="PARENT">{t("guardian.invite.parent")}</option>
              <option value="LEGAL_GUARDIAN">{t("guardian.invite.legal")}</option>
            </Select>
          )}
        </Field>
        <OfflineNotice />
        <SubmitButton loading={formState.isSubmitting} disabled={!online}>
          {t("guardian.invite.submit")}
        </SubmitButton>
      </form>
    </Panel>
  );
}

const stateStatus: Record<string, "ok" | "pending" | "blocked"> = {
  ACTIVE: "ok",
  ACTIVE_MINOR: "ok",
  PENDING_EMAIL: "pending",
  PENDING_GUARDIAN_CONSENT: "pending",
  RESTRICTED: "blocked",
};

function Dashboard({ me }: { me: Me }) {
  const t = useT();
  const state = me.user.account_state;
  const stateKey = `dashboard.state.${state}` as MessageKey;
  return (
    <PageContainer>
      <PageTitle lead={`${t("dashboard.welcome")} ${me.user.display_name}`}>{t("dashboard.title")}</PageTitle>
      <div className="flex flex-col gap-6">
        <Panel>
          <div className="flex flex-col gap-3">
            <StatusLabel status={stateStatus[state] ?? "neutral"}>
              {state.replaceAll("_", " ").toLowerCase()}
            </StatusLabel>
            <p>{t(stateKey) ?? state}</p>
            {me.requires_totp_setup ? (
              <Banner tone="warning" title="Two-step sign-in is required for your role.">
                <Link href="/dashboard/security" className="text-primary underline underline-offset-4">
                  Set up two-step sign-in
                </Link>
              </Banner>
            ) : null}
          </div>
        </Panel>
        {state === "PENDING_GUARDIAN_CONSENT" ? <GuardianInvite /> : null}
        <section aria-labelledby="next">
          <h2 id="next" className="mb-2 text-xl font-semibold">
            {t("dashboard.next.title")}
          </h2>
          <EmptyState title={t("dashboard.next.title")}>{t("dashboard.next.empty")}</EmptyState>
          <ul className="mt-4 flex flex-col gap-2">
            <li>
              <Link href="/dashboard/privacy" className="text-primary underline underline-offset-4">
                {t("nav.privacy")}
              </Link>
            </li>
            <li>
              <Link href="/dashboard/security" className="text-primary underline underline-offset-4">
                {t("nav.security")}
              </Link>
            </li>
          </ul>
        </section>
      </div>
    </PageContainer>
  );
}

export default function DashboardPage() {
  return <RequireUser>{(me) => <Dashboard me={me} />}</RequireUser>;
}
