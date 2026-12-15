import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import Link from "next/link";
import type { ReactNode } from "react";

import { Providers } from "@/components/providers";
import { ServiceWorkerRegistration } from "@/components/service-worker";
import { OfflineBanner, Preferences, SiteHeader } from "@/components/shell";
import { getLocale, getMessages, getTheme } from "@/lib/i18n-server";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "ExamVerse", template: "%s · ExamVerse" },
  description: "Verified previous-year questions and honest practice for Indian competitive exams.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: ReactNode }) {
  await headers(); // per-request rendering: the CSP nonce from proxy.ts is applied to Next's scripts
  const locale = await getLocale();
  const theme = await getTheme();
  const { t } = await getMessages();
  return (
    <html lang={locale} data-theme={theme}>
      <body className="flex min-h-dvh flex-col bg-page text-text antialiased">
        <Providers locale={locale}>
          <SiteHeader />
          <OfflineBanner />
          <ServiceWorkerRegistration />
          <main id="main" className="flex-1" tabIndex={-1}>
            {children}
          </main>
          <footer className="border-t border-border bg-content">
            <div className="mx-auto flex max-w-[1200px] flex-col gap-4 px-4 py-6 text-sm text-muted md:flex-row md:items-center md:justify-between md:px-6">
              <div className="flex flex-col gap-1">
                <Link href="/privacy" className="text-primary underline underline-offset-4">
                  {t("footer.privacy")}
                </Link>
                <p>{t("footer.note")}</p>
                <p>{t("footer.independence")}</p>
              </div>
              <Preferences theme={theme} />
            </div>
          </footer>
        </Providers>
      </body>
    </html>
  );
}
