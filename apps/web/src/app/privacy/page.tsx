import { Banner, ErrorState } from "@examverse/ui";
import type { Metadata } from "next";

import { Markdown } from "@/components/markdown";
import { PageContainer, PageTitle } from "@/components/layout";
import { getLocale } from "@/lib/i18n-server";
import { publicGet } from "@/lib/server-api";

export const metadata: Metadata = { title: "Privacy notice" };

interface Notice {
  id: string;
  version: string;
  language: string;
  body_markdown: string;
}

export default async function PrivacyPage({ searchParams }: { searchParams: Promise<{ type?: string }> }) {
  const { type } = await searchParams;
  const noticeType = type === "CHILD_GUARDIAN" ? "CHILD_GUARDIAN" : "GENERAL";
  const locale = await getLocale();
  const res = await publicGet<Notice>(`/api/v1/consent/notices/current?type=${noticeType}&lang=${locale}`);
  return (
    <PageContainer>
      <PageTitle>{noticeType === "GENERAL" ? "Privacy notice" : "Notice for parents and guardians"}</PageTitle>
      {res.ok ? (
        <article className="flex max-w-[72ch] flex-col gap-4" lang={res.data.language}>
          <Banner tone="warning" title={`Version ${res.data.version}`}>
            This notice is a draft pending legal review. It will be replaced before launch.
          </Banner>
          <Markdown source={res.data.body_markdown} />
        </article>
      ) : (
        <ErrorState
          message="The privacy notice could not be loaded. Try again in a moment."
          requestId={res.requestId}
        />
      )}
    </PageContainer>
  );
}
