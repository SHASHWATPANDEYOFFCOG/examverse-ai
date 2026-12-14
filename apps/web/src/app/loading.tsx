import { Skeleton } from "@examverse/ui";

import { PageContainer } from "@/components/layout";

export default function Loading() {
  return (
    <PageContainer>
      <Skeleton className="mb-4 h-9 w-2/3 max-w-md" />
      <Skeleton className="mb-2 h-4 w-full max-w-prose" />
      <Skeleton className="h-4 w-5/6 max-w-prose" />
    </PageContainer>
  );
}
