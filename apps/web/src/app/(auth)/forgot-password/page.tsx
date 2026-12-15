"use client";

import { Banner, Field, Input, SubmitButton } from "@examverse/ui";
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage } from "@/lib/api";
import { useFieldError, useT } from "@/lib/i18n-client";

const schema = z.object({ email: z.string().trim().email("validation.email") });

export default function ForgotPasswordPage() {
  const t = useT();
  const fe = useFieldError();
  const online = useOnline();
  const [done, setDone] = useState(false);
  const [formError, setFormError] = useState<{ message: string; requestId?: string | null } | null>(null);
  const { register, handleSubmit, formState } = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const onSubmit = handleSubmit(async (v) => {
    setFormError(null);
    try {
      await call(() => api.POST("/api/v1/auth/password/forgot", { body: { email: v.email } }));
      setDone(true);
    } catch (err) {
      setFormError({
        message: errorMessage(err, "The request failed."),
        requestId: err instanceof ApiError ? err.problem.request_id : null,
      });
    }
  });
  return (
    <PageContainer narrow>
      <PageTitle>{t("auth.forgot.title")}</PageTitle>
      {done ? (
        <Banner tone="success" title={t("auth.forgot.done")} />
      ) : (
        <Panel>
          <form method="post" onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
            <FormError message={formError?.message ?? null} requestId={formError?.requestId} />
            <Field label={t("auth.email")} error={fe(formState.errors.email?.message)}>
              {({ id, describedBy, invalid }) => (
                <Input
                  id={id}
                  type="email"
                  autoComplete="email"
                  aria-describedby={describedBy}
                  aria-invalid={invalid}
                  {...register("email")}
                />
              )}
            </Field>
            <OfflineNotice />
            <SubmitButton loading={formState.isSubmitting} disabled={!online}>
              {t("auth.forgot.submit")}
            </SubmitButton>
          </form>
        </Panel>
      )}
    </PageContainer>
  );
}
