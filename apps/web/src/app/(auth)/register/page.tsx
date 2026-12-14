"use client";

import { Banner, Button, Checkbox, Field, Input, Select, Skeleton } from "@examverse/ui";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { useOnline } from "@/components/shell";
import { isAdult } from "@/lib/age";
import { api, ApiError, call, errorMessage, fieldErrors } from "@/lib/api";
import { useLocale, useT } from "@/lib/i18n-client";

const schema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(8, "Use at least 8 characters.").max(128, "Use at most 128 characters."),
  display_name: z.string().trim().min(1, "Enter a name.").max(80, "Use at most 80 characters."),
  date_of_birth: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Enter your date of birth."),
  account_type: z.enum(["STUDENT", "GUARDIAN"]),
  preferred_language: z.enum(["en", "hi"]),
  consent: z.boolean().optional(),
});
type Values = z.infer<typeof schema>;

export default function RegisterPage() {
  const t = useT();
  const locale = useLocale();
  const online = useOnline();
  const [done, setDone] = useState(false);
  const [formError, setFormError] = useState<{ message: string; requestId?: string | null } | null>(null);
  const [minorClosed, setMinorClosed] = useState(false);
  const notice = useQuery({
    queryKey: ["notice", "GENERAL", locale],
    queryFn: () =>
      call(() => api.GET("/api/v1/consent/notices/current", { params: { query: { type: "GENERAL", lang: locale } } })),
  });
  const { register, handleSubmit, control, setError, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { account_type: "STUDENT", preferred_language: locale, consent: false },
  });
  const formRef = useRef<HTMLFormElement>(null);
  // The DOB the input actually shows. A date typed before hydration is read into the form state by React Hook Form when
  // it registers the field, but useWatch is not told, so the age check (and the consent box) would never react. Track
  // the visible value from mount and from every change instead (E2E: "typed before the page finishes loading").
  const [dobInput, setDobInput] = useState<string | null>(null);
  useEffect(() => {
    const el = formRef.current?.elements.namedItem("date_of_birth");
    if (el instanceof HTMLInputElement && el.value) setDobInput(el.value);
  }, []);
  const watchedDob = useWatch({ control, name: "date_of_birth" }) ?? "";
  const dob = dobInput ?? watchedDob;
  const dobField = register("date_of_birth");
  const adult = isAdult(dob);

  const onSubmit = handleSubmit(async (v) => {
    setFormError(null);
    setMinorClosed(false);
    if (adult && !v.consent) {
      setError("consent", { message: "Accept the privacy notice to create an account." });
      return;
    }
    const noticeId = notice.data?.data.id;
    try {
      await call(() =>
        api.POST("/api/v1/auth/register", {
          body: {
            email: v.email,
            password: v.password,
            display_name: v.display_name,
            date_of_birth: v.date_of_birth,
            account_type: v.account_type,
            preferred_language: v.preferred_language,
            consents: adult && noticeId ? [{ purpose: "ACCOUNT", notice_id: noticeId }] : [],
          },
        }),
      );
      setDone(true);
    } catch (err) {
      if (err instanceof ApiError && err.code === "minor_registration_unavailable") {
        setMinorClosed(true);
        return;
      }
      const fields = fieldErrors(err);
      for (const [k, m] of Object.entries(fields)) setError(k as keyof Values, { message: m });
      setFormError({
        message: errorMessage(err, "Registration failed."),
        requestId: err instanceof ApiError ? err.problem.request_id : null,
      });
    }
  });

  if (done) {
    return (
      <PageContainer narrow>
        <PageTitle>{t("auth.register.done.title")}</PageTitle>
        <Banner tone="success" title={t("auth.register.done.title")}>
          {t("auth.register.done.body")}
        </Banner>
      </PageContainer>
    );
  }

  return (
    <PageContainer narrow>
      <PageTitle>{t("auth.register.title")}</PageTitle>
      <Panel>
        <form ref={formRef} onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
          <FormError message={formError?.message ?? null} requestId={formError?.requestId} />
          {minorClosed ? <Banner tone="warning" title={t("auth.register.minorClosed")} /> : null}
          <Field label={t("auth.displayName")} error={formState.errors.display_name?.message}>
            {({ id, describedBy, invalid }) => (
              <Input
                id={id}
                autoComplete="nickname"
                aria-describedby={describedBy}
                aria-invalid={invalid}
                {...register("display_name")}
              />
            )}
          </Field>
          <Field label={t("auth.email")} error={formState.errors.email?.message}>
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
          <Field label={t("auth.password")} hint={t("auth.passwordHint")} error={formState.errors.password?.message}>
            {({ id, describedBy, invalid }) => (
              <Input
                id={id}
                type="password"
                autoComplete="new-password"
                aria-describedby={describedBy}
                aria-invalid={invalid}
                {...register("password")}
              />
            )}
          </Field>
          <Field label={t("auth.dob")} hint={t("auth.dobHint")} error={formState.errors.date_of_birth?.message}>
            {({ id, describedBy, invalid }) => (
              <Input
                id={id}
                type="date"
                autoComplete="bday"
                aria-describedby={describedBy}
                aria-invalid={invalid}
                {...dobField}
                onChange={(event) => {
                  setDobInput(event.target.value);
                  return dobField.onChange(event);
                }}
              />
            )}
          </Field>
          <Field label={t("auth.accountType")} error={formState.errors.account_type?.message}>
            {({ id, describedBy }) => (
              <Select id={id} aria-describedby={describedBy} {...register("account_type")}>
                <option value="STUDENT">{t("auth.accountType.student")}</option>
                <option value="GUARDIAN">{t("auth.accountType.guardian")}</option>
              </Select>
            )}
          </Field>
          <Field label={t("auth.language")}>
            {({ id, describedBy }) => (
              <Select id={id} aria-describedby={describedBy} {...register("preferred_language")}>
                <option value="en">English</option>
                <option value="hi" lang="hi">
                  हिन्दी
                </option>
              </Select>
            )}
          </Field>
          {adult ? (
            <div className="flex flex-col gap-1">
              {notice.isPending ? <Skeleton className="h-6 w-full" label={t("common.loading")} /> : null}
              {notice.isError ? (
                <FormError message="The privacy notice could not be loaded, so an account cannot be created right now." />
              ) : null}
              {notice.data ? (
                <Checkbox
                  label={t("auth.consent")}
                  description={
                    <Link href="/privacy" target="_blank" className="text-primary underline underline-offset-4">
                      {t("auth.readNotice")} (v{notice.data.data.version})
                    </Link>
                  }
                  {...register("consent")}
                />
              ) : null}
              {formState.errors.consent ? (
                <p className="text-sm text-error" role="alert">
                  ✕ {formState.errors.consent.message}
                </p>
              ) : null}
            </div>
          ) : null}
          <OfflineNotice />
          <Button
            type="submit"
            loading={formState.isSubmitting}
            loadingText={t("auth.register.working")}
            disabled={!online || (adult && !notice.data)}
          >
            {t("auth.register.submit")}
          </Button>
          <p className="text-sm">
            {t("auth.register.haveAccount")}{" "}
            <Link href="/login" className="text-primary underline underline-offset-4">
              {t("nav.signIn")}
            </Link>
          </p>
        </form>
      </Panel>
    </PageContainer>
  );
}
