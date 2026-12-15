"use client";

import { createContext, useContext, type ReactNode } from "react";

import { messages, type Locale, type MessageKey } from "./messages";

const LocaleContext = createContext<Locale>("en");

export function LocaleProvider({ locale, children }: { locale: Locale; children: ReactNode }) {
  return <LocaleContext.Provider value={locale}>{children}</LocaleContext.Provider>;
}

export function useLocale(): Locale {
  return useContext(LocaleContext);
}

export function useT(): (key: MessageKey) => string {
  const locale = useLocale();
  return (key) => messages[locale][key];
}

/** Field errors: client-side Zod messages are message keys (translated here); server messages pass through. */
export function useFieldError(): (message: string | undefined) => string | undefined {
  const t = useT();
  return (message) => (message && message in messages.en ? t(message as MessageKey) : message);
}
