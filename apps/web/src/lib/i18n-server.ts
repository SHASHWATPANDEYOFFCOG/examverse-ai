import "server-only";

import { cookies } from "next/headers";

import { isLocale, messages, type Locale } from "./messages";

export const LOCALE_COOKIE = "ev_lang";
export const THEME_COOKIE = "ev_theme";
export type Theme = "light" | "dark" | "system";

export async function getLocale(): Promise<Locale> {
  const value = (await cookies()).get(LOCALE_COOKIE)?.value;
  return isLocale(value) ? value : "en";
}

export async function getTheme(): Promise<Theme> {
  const value = (await cookies()).get(THEME_COOKIE)?.value;
  return value === "dark" || value === "system" ? value : "light";
}

export async function getMessages() {
  const locale = await getLocale();
  return { locale, t: (key: keyof (typeof messages)["en"]) => messages[locale][key] };
}
