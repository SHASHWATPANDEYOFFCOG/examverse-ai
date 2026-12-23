"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Gate } from "@/components/gate";
import { cx } from "@/components/ui";
import { useSession } from "@/lib/session";

const tabs = [
  { href: "/admin", label: "Overview", admin: false },
  { href: "/admin/review", label: "Review queue", admin: false },
  { href: "/admin/links", label: "Repetition links", admin: false },
  { href: "/admin/sources", label: "Sources & rights", admin: false },
  { href: "/admin/complaints", label: "Complaints", admin: true },
  { href: "/admin/users", label: "Users", admin: true },
  { href: "/admin/audit", label: "Audit log", admin: true },
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { can } = useSession();
  return (
    <Gate role="REVIEWER">
      <div className="border-b border-line bg-content">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="flex items-baseline justify-between gap-3 pt-6">
            <h1 className="font-serif text-2xl font-semibold text-primary-deep">Editorial console</h1>
            <span className="text-sm text-muted">Every action here is recorded in the audit log.</span>
          </div>
          <nav aria-label="Editorial" className="-mb-px mt-4 flex gap-1 overflow-x-auto">
            {tabs
              .filter((t) => !t.admin || can("ADMIN"))
              .map((t) => {
                const on = t.href === "/admin" ? path === "/admin" : path.startsWith(t.href);
                return (
                  <Link
                    key={t.href}
                    href={t.href}
                    aria-current={on ? "page" : undefined}
                    className={cx(
                      "whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium",
                      on ? "border-accent text-primary-deep" : "border-transparent text-muted hover:text-primary",
                    )}
                  >
                    {t.label}
                  </Link>
                );
              })}
          </nav>
        </div>
      </div>
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">{children}</div>
    </Gate>
  );
}
