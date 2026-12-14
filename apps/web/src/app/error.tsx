"use client";

import { ErrorState } from "@examverse/ui";

import { PageContainer } from "@/components/layout";

export default function RouteError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <PageContainer narrow>
      <ErrorState
        message="This page could not be shown. Your data is safe."
        requestId={error.digest ?? null}
        onRetry={reset}
      />
    </PageContainer>
  );
}
