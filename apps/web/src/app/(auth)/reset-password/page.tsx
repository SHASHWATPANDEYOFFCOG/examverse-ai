"use client";

import { Banner, Button, Field, Input, SubmitButton } from "@examverse/ui";
import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage, fieldErrors } from "@/lib/api";
import { useFieldError, useT } from "@/lib/i18n-client";

const schema = z.object({
  new_password: z.string().min(8, "validation.min8").max(128, "validation.max128"),
});

function ResetForm() {
  const t = useT();
  const fe = useFieldError();
  const online = useOnline();
  const token = useSearchParams().get("token");
  const [done, setDone] = useState(false);
  const [formError, setFormError] = useState<{ message: string; requestId?: string | null } | null>(null);
  const { register, handleSubmit, setError, formState } = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
  });
  if (!token) return <Banner tone="warning" title="This page needs the link from your password reset email." />;
  if (done)
    return (
      <div className="flex flex-col gap-4">
        <Banner tone="success" title={t("auth.reset.done")} />
        <Button asChild>
          <Link href="/login">{t("nav.signIn")}</Link>
        </Button>
      </div>
    );
  const onSubmit = handleSubmit(async (v) => {
    setFormError(null);
    try {
      await call(() => api.POST("/api/v1/auth/password/reset", { body: { token, new_password: v.new_password } }));
      setDone(true);
    } catch (err) {
      const f = fieldErrors(err);
      if (f.password || f.new_password) setError("new_password", { message: f.password ?? f.new_password });
      setFormError({
        message: errorMessage(err, "The password could not be changed."),
        requestId: err instanceof ApiError ? err.problem.request_id : null,
      });
    }
  });
  return (
    <Panel>
      <form method="post" onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        <FormError message={formError?.message ?? null} requestId={formError?.requestId} />
        <Field
          label={t("auth.reset.new")}
          hint={t("auth.passwordHint")}
          error={fe(formState.errors.new_password?.message)}
        >
          {({ id, describedBy, invalid }) => (
            <Input
              id={id}
              type="password"
              autoComplete="new-password"
              aria-describedby={describedBy}
              aria-invalid={invalid}
              {...register("new_password")}
            />
          )}
        </Field>
        <OfflineNotice />
        <SubmitButton loading={formState.isSubmitting} disabled={!online}>
          {t("auth.reset.submit")}
        </SubmitButton>
      </form>
    </Panel>
  );
}

export default function ResetPasswordPage() {
  const t = useT();
  return (
    <PageContainer narrow>
      <PageTitle>{t("auth.reset.title")}</PageTitle>
      <Suspense>
        <ResetForm />
      </Suspense>
    </PageContainer>
  );
}
