"use client";

import { Banner } from "@examverse/ui";
import type { ReactNode } from "react";

import { useT } from "@/lib/i18n-client";

import { useOnline } from "./shell";

export function Panel({ children, title }: { children: ReactNode; title?: string }) {
  return (
    <section className="rounded-md border border-border bg-content p-5 md:p-6">
      {title ? <h2 className="mb-4 text-lg font-semibold md:text-xl">{title}</h2> : null}
      {children}
    </section>
  );
}

/** Form-level error with the support reference; announced as an alert. */
export function FormError({ message, requestId }: { message: string | null; requestId?: string | null }) {
  if (!message) return null;
  return (
    <Banner tone="error" title={message}>
      {requestId ? <p className="text-muted">Reference: {requestId}</p> : null}
    </Banner>
  );
}

/** Network-dependent actions are disabled while offline, with the reason shown. */
export function OfflineNotice() {
  const online = useOnline();
  const t = useT();
  if (online) return null;
  return <p className="text-sm text-warning-text">{t("common.offlineAction")}</p>;
}
