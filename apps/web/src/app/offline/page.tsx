import type { Metadata } from "next";
import Link from "next/link";

import { PageContainer, PageTitle } from "@/components/layout";
import { getMessages } from "@/lib/i18n-server";

export const metadata: Metadata = { title: "Offline" };

/** Served by the service worker when a page is opened without a connection. Holds no personal data: it is cached. */
export default async function OfflinePage() {
  const { t } = await getMessages();
  return (
    <PageContainer narrow>
      <PageTitle lead={t("offline.page.lead")}>{t("offline.page.title")}</PageTitle>
      <p className="mb-4 text-muted-page">{t("offline.page.body")}</p>
      <Link href="/" className="text-primary underline underline-offset-4">
        {t("offline.page.retry")}
      </Link>
    </PageContainer>
  );
}
