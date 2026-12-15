"use client";

import { Banner, ErrorState, Skeleton } from "@examverse/ui";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { PageContainer } from "@/components/layout";
import { OfflineState } from "@/components/query-state";
import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n-client";
import { hasRole, useMe, type Me } from "@/lib/session";

/** Client-side guard for signed-in pages. The API enforces every rule; this only routes and explains. */
export function RequireUser({ roles, children }: { roles?: string[]; children: (me: Me) => ReactNode }) {
  const t = useT();
  const router = useRouter();
  const pathname = usePathname();
  const { data: me, isPending, isError, error, refetch, fetchStatus } = useMe();
  useEffect(() => {
    if (!isPending && me === null) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [isPending, me, router, pathname]);

  if (isPending && fetchStatus === "paused") {
    // Offline with nothing cached: say so instead of showing a skeleton that never resolves.
    return (
      <PageContainer narrow>
        <OfflineState />
      </PageContainer>
    );
  }
  if (isPending || me === null) {
    return (
      <PageContainer>
        <Skeleton className="mb-4 h-9 w-1/2 max-w-sm" label={t("common.loading")} />
        <Skeleton className="h-32 w-full" label={t("common.loading")} />
      </PageContainer>
    );
  }
  if (isError) {
    return (
      <PageContainer narrow>
        <ErrorState
          title={t("error.title")}
          message={t("access.loadFailed")}
          requestId={error instanceof ApiError ? error.problem.request_id : null}
          onRetry={() => void refetch()}
          retryLabel={t("common.retry")}
          referenceLabel={t("common.reference")}
        />
      </PageContainer>
    );
  }
  if (roles && !hasRole(me, ...roles)) {
    return (
      <PageContainer narrow>
        <Banner tone="warning" title={t("access.deniedTitle")}>
          {t("access.deniedBody")}
        </Banner>
      </PageContainer>
    );
  }
  return <>{children(me)}</>;
}
