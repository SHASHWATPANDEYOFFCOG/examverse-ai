"use client";

import { Banner } from "@examverse/ui";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { PageContainer } from "@/components/layout";
import { RequireUser } from "@/components/require-user";
import type { Me } from "@/lib/session";

const LINKS = [
  { href: "/admin", label: "Overview" },
  { href: "/admin/users", label: "Users" },
  { href: "/admin/audit", label: "Audit log" },
];

export function AdminShell({ title, children }: { title: string; children: (me: Me) => ReactNode }) {
  const pathname = usePathname();
  return (
    <RequireUser roles={["ADMIN", "SUPER_ADMIN"]}>
      {(me) => (
        <PageContainer lang="en">
          <nav aria-label="Admin" className="mb-6 flex gap-6 overflow-x-auto border-b border-border">
            {LINKS.map((l) => (
              <Link
                key={l.href}
                href={l.href}
                aria-current={pathname === l.href ? "page" : undefined}
                className={`inline-flex min-h-11 items-center border-b-2 text-sm font-medium ${pathname === l.href ? "border-accent text-text" : "border-transparent text-muted-page hover:text-text"}`}
              >
                {l.label}
              </Link>
            ))}
          </nav>
          <h1 className="mb-6 text-2xl font-semibold md:text-[32px]">{title}</h1>
          {!me.mfa_satisfied ? (
            <Banner tone="warning" title="Two-step sign-in is required for admin tools.">
              <Link href="/dashboard/security" className="text-primary underline underline-offset-4">
                Set up two-step sign-in
              </Link>{" "}
              or sign in again with your code.
            </Banner>
          ) : (
            children(me)
          )}
        </PageContainer>
      )}
    </RequireUser>
  );
}
