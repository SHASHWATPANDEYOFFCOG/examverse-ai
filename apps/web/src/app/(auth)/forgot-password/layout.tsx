import type { ReactNode } from "react";

import { translatedTitle } from "@/lib/page-title";

export const generateMetadata = translatedTitle("auth.forgot.title");

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
