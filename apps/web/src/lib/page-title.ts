import type { Metadata } from "next";

import { getMessages } from "@/lib/i18n-server";
import type { MessageKey } from "@/lib/messages";

const TEMPLATE = "%s · ExamVerse";

/**
 * A route title with the site suffix. Next resets the inherited title template under any layout whose title is a
 * plain string, so every route layout passes the template on to its children as well.
 */
export function titled(text: string): Metadata["title"] {
  return { absolute: TEMPLATE.replace("%s", text), template: TEMPLATE };
}

/**
 * Per-route document titles for client pages (WCAG 2.4.2). A client page cannot export metadata, so each route has a
 * thin server layout that uses this. Titles of translated pages follow the reader's language.
 */
export function translatedTitle(key: MessageKey) {
  return async function generateMetadata(): Promise<Metadata> {
    const { t } = await getMessages();
    return { title: titled(t(key)) };
  };
}
