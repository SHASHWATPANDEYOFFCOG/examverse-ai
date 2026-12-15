import type { Metadata } from "next";
import type { ReactNode } from "react";

import { titled } from "@/lib/page-title";

// English-only page: the title is English, like the page.
export const metadata: Metadata = { title: titled("Sign-in security") };

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
