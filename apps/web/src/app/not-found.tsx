import Link from "next/link";

import { PageContainer, PageTitle } from "@/components/layout";
import { getMessages } from "@/lib/i18n-server";

export default async function NotFound() {
  const { t } = await getMessages();
  return (
    <PageContainer narrow>
      <PageTitle lead={t("notFound.lead")}>{t("notFound.title")}</PageTitle>
      <Link href="/" className="text-primary underline underline-offset-4">
        {t("error.home")}
      </Link>
    </PageContainer>
  );
}
