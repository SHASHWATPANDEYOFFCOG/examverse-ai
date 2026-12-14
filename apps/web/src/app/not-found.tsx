import Link from "next/link";

import { PageContainer, PageTitle } from "@/components/layout";

export default function NotFound() {
  return (
    <PageContainer narrow>
      <PageTitle lead="The page may have moved, or the link may be incomplete.">Page not found</PageTitle>
      <Link href="/" className="text-primary underline underline-offset-4">
        Go to the home page
      </Link>
    </PageContainer>
  );
}
