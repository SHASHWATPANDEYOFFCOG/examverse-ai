import { EmptyState, ErrorState, Skeleton } from "@examverse/ui";
import Link from "next/link";

import { PageContainer } from "@/components/layout";

/** Load failure on a server-rendered content page: says what happened and offers a reload (a plain link). */
export function LoadError({
  status,
  requestId,
  what,
  retryHref,
}: {
  status: number;
  requestId: string | null;
  what: string;
  retryHref: string;
}) {
  const message =
    status === 503
      ? `${what} cannot be shown right now because the content service is unavailable. Try again in a few minutes.`
      : status === 400
        ? "That page link is no longer valid. Start again from the first page."
        : `${what} could not be loaded.`;
  return (
    <div className="flex flex-col gap-3">
      <ErrorState message={message} requestId={requestId} />
      <Link href={retryHref} className="self-start text-primary underline underline-offset-4">
        {status === 400 ? "Go to the first page" : "Try again"}
      </Link>
    </div>
  );
}

export function ListSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <PageContainer lang="en">
      <Skeleton className="mb-6 h-9 w-1/2 max-w-sm" label="Loading" />
      <div className="flex flex-col gap-3">
        {Array.from({ length: rows }, (_, i) => (
          <Skeleton key={i} className="h-24 w-full" label="Loading" />
        ))}
      </div>
    </PageContainer>
  );
}

export { EmptyState };
