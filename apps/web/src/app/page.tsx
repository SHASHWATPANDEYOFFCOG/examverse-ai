import { Banner } from "@examverse/ui";
import Link from "next/link";

import { PageContainer } from "@/components/layout";
import { getMessages } from "@/lib/i18n-server";

export default async function HomePage() {
  const { t } = await getMessages();
  const principles = [
    ["home.p1.title", "home.p1.body"],
    ["home.p2.title", "home.p2.body"],
    ["home.p3.title", "home.p3.body"],
    ["home.p4.title", "home.p4.body"],
  ] as const;
  return (
    <PageContainer>
      <section className="flex flex-col gap-5 border-b border-border pb-10">
        <p className="text-sm font-medium text-muted-page">{t("brand.tagline")}</p>
        <h1 className="max-w-3xl text-[28px] font-semibold leading-tight md:text-[40px]">{t("home.title")}</h1>
        <p className="max-w-prose text-lg text-text">{t("home.lead")}</p>
        <div className="flex flex-wrap gap-3">
          <Link
            href="/register"
            className="inline-flex min-h-11 items-center rounded-md bg-primary-solid px-4 font-medium text-on-primary hover:bg-primary-deep"
          >
            {t("home.cta.register")}
          </Link>
          <Link
            href="/login"
            className="inline-flex min-h-11 items-center rounded-md border border-primary bg-content px-4 font-medium text-primary hover:bg-soft"
          >
            {t("home.cta.signIn")}
          </Link>
        </div>
      </section>
      <section className="py-8">
        <Banner tone="info" title={t("home.status.title")}>
          {t("home.status.body")}
        </Banner>
      </section>
      <section aria-labelledby="principles" className="pb-4">
        <h2 id="principles" className="mb-4 text-xl font-semibold md:text-2xl">
          {t("home.principles.title")}
        </h2>
        <dl className="divide-y divide-border border-y border-border bg-content">
          {principles.map(([title, body]) => (
            <div key={title} className="grid gap-1 px-4 py-4 md:grid-cols-[240px_1fr] md:gap-6">
              <dt className="font-semibold">{t(title)}</dt>
              <dd className="text-text">{t(body)}</dd>
            </div>
          ))}
        </dl>
      </section>
    </PageContainer>
  );
}
