"use client";

import { Banner, Button, ErrorState, Spinner } from "@examverse/ui";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef } from "react";

import { PageContainer, PageTitle } from "@/components/layout";
import { api, ApiError, call, errorMessage } from "@/lib/api";
import { useT } from "@/lib/i18n-client";

function Verify() {
  const t = useT();
  const token = useSearchParams().get("token");
  const started = useRef(false);
  const verify = useMutation({
    mutationFn: (tok: string) => call(() => api.POST("/api/v1/auth/verify-email", { body: { token: tok } })),
  });
  useEffect(() => {
    if (token && !started.current) {
      started.current = true;
      verify.mutate(token);
    }
  }, [token, verify]);

  if (!token) return <Banner tone="warning" title={t("auth.verify.missing")} />;
  if (verify.isPending || verify.isIdle)
    return (
      <p className="inline-flex items-center gap-2">
        <Spinner /> {t("auth.verify.working")}
      </p>
    );
  if (verify.isError)
    return (
      <ErrorState
        message={errorMessage(verify.error, "This link is invalid or has expired.")}
        requestId={verify.error instanceof ApiError ? verify.error.problem.request_id : null}
      />
    );
  return (
    <div className="flex flex-col gap-4">
      <Banner tone="success" title={t("auth.verify.done")} />
      <Button asChild>
        <Link href="/login">{t("nav.signIn")}</Link>
      </Button>
    </div>
  );
}

export default function VerifyEmailPage() {
  const t = useT();
  return (
    <PageContainer narrow>
      <PageTitle>{t("auth.verify.title")}</PageTitle>
      <Suspense>
        <Verify />
      </Suspense>
    </PageContainer>
  );
}
