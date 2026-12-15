"use client";

import { Banner, EmptyState, ErrorState, Skeleton } from "@examverse/ui";
import type { ReactNode } from "react";

import { ApiError, errorMessage } from "@/lib/api";
import { useT } from "@/lib/i18n-client";

/** What a query exposes that these states need (TanStack Query v5 result). */
export interface QueryLike {
  isPending: boolean;
  isError: boolean;
  error: unknown;
  fetchStatus: "fetching" | "paused" | "idle";
  refetch: () => unknown;
}

/**
 * Shown instead of a skeleton when a query cannot start because the device is offline. With networkMode "online",
 * TanStack Query pauses such a query (status pending, fetchStatus paused) and a skeleton would spin forever.
 */
export function OfflineState() {
  const t = useT();
  return (
    <Banner tone="warning" role="status" title={t("offline.loadTitle")}>
      {t("offline.loadBody")}
    </Banner>
  );
}

/**
 * Loading, offline, error and (optionally) empty states for one query. Renders nothing once data is there, so the
 * caller renders its success state next to it.
 */
export function QueryState({
  q,
  empty,
  emptyTitle,
  emptyBody,
  errorFallback,
  skeletonClassName = "h-20 w-full",
  forbidden,
}: {
  q: QueryLike;
  empty?: boolean;
  emptyTitle?: string;
  /** What to do next when there is nothing yet. */
  emptyBody?: ReactNode;
  errorFallback: string;
  skeletonClassName?: string;
  /** Shown for a 403 (the feature is not available to this account) instead of an error. */
  forbidden?: ReactNode;
}) {
  const t = useT();
  if (q.isPending && q.fetchStatus === "paused") return <OfflineState />;
  if (q.isPending) return <Skeleton className={skeletonClassName} label={t("common.loading")} />;
  if (q.isError) {
    if (forbidden && q.error instanceof ApiError && q.error.status === 403) return <>{forbidden}</>;
    return (
      <ErrorState
        title={t("error.title")}
        message={errorMessage(q.error, errorFallback)}
        requestId={q.error instanceof ApiError ? q.error.problem.request_id : null}
        onRetry={() => void q.refetch()}
        retryLabel={t("common.retry")}
        referenceLabel={t("common.reference")}
      />
    );
  }
  if (empty && emptyTitle) return <EmptyState title={emptyTitle}>{emptyBody}</EmptyState>;
  return null;
}
