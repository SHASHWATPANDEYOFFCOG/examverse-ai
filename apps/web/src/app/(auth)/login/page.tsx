"use client";

import { Field, Input, SubmitButton } from "@examverse/ui";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage } from "@/lib/api";
import { useFieldError, useT } from "@/lib/i18n-client";
import { safeNext } from "@/lib/safe-redirect";
import { ME_KEY } from "@/lib/session";

const schema = z.object({
  email: z.string().trim().email("validation.email"),
  password: z.string().min(1, "validation.password"),
  totp_code: z
    .string()
    .trim()
    .regex(/^(\d{6})?$/, "validation.totp")
    .optional(),
});
type Values = z.infer<typeof schema>;

/** Only same-site relative paths are accepted as a return target (no open redirect). */
function LoginForm() {
  const t = useT();
  const fe = useFieldError();
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const online = useOnline();
  const [needTotp, setNeedTotp] = useState(false);
  const [formError, setFormError] = useState<{ message: string; requestId?: string | null } | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const body = {
        email: values.email,
        password: values.password,
        ...(values.totp_code ? { totp_code: values.totp_code } : {}),
      };
      const env = await call(() => api.POST("/api/v1/auth/login", { body }));
      if (env.data.requires_totp) {
        setNeedTotp(true);
        return;
      }
      await qc.invalidateQueries({ queryKey: ME_KEY });
      router.replace(safeNext(params.get("next")));
      router.refresh();
    } catch (err) {
      setFormError({
        message: errorMessage(err, "Sign-in failed."),
        requestId: err instanceof ApiError ? err.problem.request_id : null,
      });
    }
  });

  return (
    <Panel>
      <form method="post" onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        <FormError message={formError?.message ?? null} requestId={formError?.requestId} />
        <Field label={t("auth.email")} error={fe(formState.errors.email?.message)}>
          {({ id, describedBy, invalid }) => (
            <Input
              id={id}
              type="email"
              autoComplete="username"
              aria-describedby={describedBy}
              aria-invalid={invalid}
              {...register("email")}
            />
          )}
        </Field>
        <Field label={t("auth.password")} error={fe(formState.errors.password?.message)}>
          {({ id, describedBy, invalid }) => (
            <Input
              id={id}
              type="password"
              autoComplete="current-password"
              aria-describedby={describedBy}
              aria-invalid={invalid}
              {...register("password")}
            />
          )}
        </Field>
        {needTotp ? (
          <Field
            label={t("auth.totp")}
            hint={t("auth.signIn.totpNeeded")}
            error={fe(formState.errors.totp_code?.message)}
          >
            {({ id, describedBy, invalid }) => (
              <Input
                id={id}
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                autoFocus
                aria-describedby={describedBy}
                aria-invalid={invalid}
                {...register("totp_code")}
              />
            )}
          </Field>
        ) : null}
        <OfflineNotice />
        <SubmitButton loading={formState.isSubmitting} loadingText={t("auth.signIn.working")} disabled={!online}>
          {t("auth.signIn.submit")}
        </SubmitButton>
        <div className="flex flex-col gap-2 text-sm">
          <Link href="/forgot-password" className="text-primary underline underline-offset-4">
            {t("auth.signIn.forgot")}
          </Link>
          <p>
            {t("auth.signIn.noAccount")}{" "}
            <Link href="/register" className="text-primary underline underline-offset-4">
              {t("nav.register")}
            </Link>
          </p>
        </div>
      </form>
    </Panel>
  );
}

export default function LoginPage() {
  const t = useT();
  return (
    <PageContainer narrow>
      <PageTitle>{t("auth.signIn.title")}</PageTitle>
      <Suspense>
        <LoginForm />
      </Suspense>
    </PageContainer>
  );
}
