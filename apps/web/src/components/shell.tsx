"use client";

import { cn } from "@examverse/ui";
import { Menu, WifiOff } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState, useSyncExternalStore } from "react";

import { useLocale, useT } from "@/lib/i18n-client";
import type { MessageKey } from "@/lib/messages";
import { hasRole, useMe, useSignOut } from "@/lib/session";

function setPrefCookie(name: string, value: string) {
  document.cookie = `${name}=${encodeURIComponent(value)}; Path=/; Max-Age=31536000; SameSite=Lax`;
}

function subscribeOnline(cb: () => void) {
  window.addEventListener("online", cb);
  window.addEventListener("offline", cb);
  return () => {
    window.removeEventListener("online", cb);
    window.removeEventListener("offline", cb);
  };
}

export function useOnline(): boolean {
  return useSyncExternalStore(
    subscribeOnline,
    () => navigator.onLine,
    () => true,
  );
}

export function OfflineBanner() {
  const online = useOnline();
  const t = useT();
  if (online) return null;
  return (
    <div role="status" className="border-b border-border bg-content px-4 py-2 text-sm text-text">
      <span className="inline-flex items-center gap-2">
        <WifiOff aria-hidden="true" className="size-4" />
        <strong className="font-semibold">{t("offline.chip")}.</strong> {t("offline.banner")}
      </span>
    </div>
  );
}

function NavLink({ href, label }: { href: string; label: string }) {
  const pathname = usePathname();
  const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "inline-flex min-h-11 items-center border-b-2 px-1 text-sm font-medium",
        active ? "border-accent text-on-primary" : "border-transparent text-on-primary/90 hover:border-on-primary/50",
      )}
    >
      {label}
    </Link>
  );
}

function useNavItems(): { href: string; key: MessageKey }[] {
  const { data: me } = useMe();
  const items: { href: string; key: MessageKey }[] = [
    { href: "/", key: "nav.home" },
    { href: "/exams", key: "nav.exams" },
    { href: "/questions", key: "nav.questions" },
  ];
  if (me) items.push({ href: "/dashboard", key: "nav.dashboard" });
  if (hasRole(me, "GUARDIAN")) items.push({ href: "/guardian", key: "nav.guardian" });
  if (hasRole(me, "ADMIN", "SUPER_ADMIN")) items.push({ href: "/admin", key: "nav.admin" });
  return items;
}

function AccountActions() {
  const t = useT();
  const { data: me, isPending } = useMe();
  const signOut = useSignOut();
  if (isPending) return <span className="h-9 w-24" aria-hidden="true" />;
  if (!me) {
    return (
      <div className="flex items-center gap-2">
        <Link
          href="/login"
          className="inline-flex min-h-11 items-center px-2 text-sm font-medium text-on-primary underline-offset-4 hover:underline"
        >
          {t("nav.signIn")}
        </Link>
        <Link
          href="/register"
          className="inline-flex min-h-11 items-center rounded-md border border-on-primary px-3 text-sm font-medium text-on-primary hover:bg-primary-deep"
        >
          {t("nav.register")}
        </Link>
      </div>
    );
  }
  return (
    <div className="flex items-center gap-3">
      <span className="hidden max-w-40 truncate text-sm text-on-primary md:inline" title={me.user.email ?? undefined}>
        {me.user.display_name}
      </span>
      <button
        type="button"
        onClick={() => signOut.mutate()}
        disabled={signOut.isPending}
        className="inline-flex min-h-11 items-center rounded-md border border-on-primary px-3 text-sm font-medium text-on-primary hover:bg-primary-deep disabled:opacity-60"
      >
        {t("nav.signOut")}
      </button>
    </div>
  );
}

export function Preferences({ theme }: { theme: "light" | "dark" | "system" }) {
  const t = useT();
  const locale = useLocale();
  const router = useRouter();
  return (
    <div className="flex flex-wrap items-center gap-4 text-sm">
      <label className="flex items-center gap-2">
        <span>{t("settings.language")}</span>
        <select
          className="min-h-9 rounded-sm border border-border-strong bg-content px-2 text-text"
          value={locale}
          onChange={(e) => {
            setPrefCookie("ev_lang", e.target.value);
            router.refresh();
          }}
        >
          <option value="en">English</option>
          <option value="hi" lang="hi">
            हिन्दी
          </option>
        </select>
      </label>
      <label className="flex items-center gap-2">
        <span>{t("settings.theme")}</span>
        <select
          className="min-h-9 rounded-sm border border-border-strong bg-content px-2 text-text"
          value={theme}
          onChange={(e) => {
            setPrefCookie("ev_theme", e.target.value);
            document.documentElement.dataset.theme = e.target.value;
            router.refresh();
          }}
        >
          <option value="light">{t("settings.theme.light")}</option>
          <option value="dark">{t("settings.theme.dark")}</option>
          <option value="system">{t("settings.theme.system")}</option>
        </select>
      </label>
    </div>
  );
}

export function SiteHeader() {
  const t = useT();
  const items = useNavItems();
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  // Close the mobile menu on navigation: adjust state during render, not in an effect.
  const [menuPath, setMenuPath] = useState(pathname);
  if (menuPath !== pathname) {
    setMenuPath(pathname);
    setOpen(false);
  }
  return (
    <header className="on-primary-surface bg-primary-solid text-on-primary">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded-sm focus:bg-content focus:px-3 focus:py-2 focus:text-text"
      >
        {t("nav.skip")}
      </a>
      <div className="mx-auto flex max-w-[1200px] items-center justify-between gap-4 px-4 py-2 md:px-6">
        <Link href="/" className="inline-flex min-h-11 items-center gap-2 text-lg font-semibold text-on-primary">
          <span aria-hidden="true" className="inline-block size-3 rotate-45 border-2 border-accent" />
          {t("brand.name")}
        </Link>
        <nav aria-label="Primary" className="hidden items-center gap-6 md:flex">
          {items.map((i) => (
            <NavLink key={i.href} href={i.href} label={t(i.key)} />
          ))}
        </nav>
        <div className="hidden md:block">
          <AccountActions />
        </div>
        <button
          type="button"
          className="inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-md border border-on-primary px-3 md:hidden"
          aria-expanded={open}
          aria-controls="mobile-menu"
          onClick={() => setOpen((v) => !v)}
        >
          <Menu aria-hidden="true" className="size-5" />
          <span>{t("nav.menu")}</span>
        </button>
      </div>
      <div id="mobile-menu" hidden={!open} className="border-t border-primary-deep px-4 pb-4 md:hidden">
        <nav aria-label="Primary (mobile)" className="flex flex-col">
          {items.map((i) => (
            <NavLink key={i.href} href={i.href} label={t(i.key)} />
          ))}
        </nav>
        <div className="mt-3">
          <AccountActions />
        </div>
      </div>
    </header>
  );
}
