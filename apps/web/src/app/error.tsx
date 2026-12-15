"use client";

import { ErrorState } from "@examverse/ui";
import Link from "next/link";

import { PageContainer, PageTitle } from "@/components/layout";
import { useT } from "@/lib/i18n-client";

export default function RouteError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const t = useT();
  return (
    <PageContainer narrow>
      <PageTitle>{t("error.title")}</PageTitle>
      <ErrorState
        title={t("error.title")}
        message={t("error.page")}
        requestId={error.digest ?? null}
        onRetry={reset}
        retryLabel={t("common.retry")}
        referenceLabel={t("common.reference")}
      />
      <Link href="/" className="mt-4 inline-block text-primary underline underline-offset-4">
        {t("error.home")}
      </Link>
    </PageContainer>
  );
}
