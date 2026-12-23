"use client";

import { BookMarked, ChevronDown, LogOut, Menu, Shield, User as UserIcon, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useSession } from "@/lib/session";
import { Logo } from "./logo";
import { cx } from "./ui";

const publicNav = [
  { href: "/exams", label: "Exams" },
  { href: "/exams/gate-cse/questions", label: "Question bank" },
  { href: "/mocks", label: "Mock tests" },
];

const studentNav = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/uploads", label: "My papers" },
];

export function SiteHeader() {
  const { status, user, can, logout } = useSession();
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const [seenPath, setSeenPath] = useState(path);
  if (seenPath !== path) {
    setSeenPath(path);
    setOpen(false);
    setMenu(false);
  }

  useEffect(() => {
    if (!menu) return;
    const close = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenu(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [menu]);

  // The live exam screen is distraction-free: no site chrome.
  if (/^\/attempts\/[^/]+$/.test(path)) return null;

  const nav = status === "authenticated" ? [...publicNav, ...studentNav] : publicNav;
  const inBank = /^\/exams\/[^/]+\/questions/.test(path) || path.startsWith("/questions/");
  const active = (href: string) =>
    href.endsWith("/questions")
      ? inBank
      : href === "/exams"
        ? path.startsWith("/exams") && !inBank
        : path === href || path.startsWith(href + "/");

  return (
    <header className="sticky top-0 z-40 border-b border-primary-deep bg-primary text-white">
      <div className="border-b border-white/10 bg-primary-deep">
        <div className="mx-auto flex h-7 max-w-6xl items-center justify-between px-4 text-xs text-white/75 sm:px-6">
          <span>Independent preparation platform · not affiliated with any examination authority</span>
          <Link href="/copyright" className="hidden hover:text-white sm:inline">
            Copyright &amp; takedown
          </Link>
        </div>
      </div>
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label="ExamVerse AI home">
          <Logo className="size-8 rounded-md ring-1 ring-white/25" />
          <span className="leading-tight">
            <span className="block font-serif text-lg font-semibold tracking-tight">ExamVerse</span>
            <span className="block text-[11px] uppercase tracking-[0.14em] text-accent">AI · PYQ &amp; mocks</span>
          </span>
        </Link>
        <nav aria-label="Main" className="hidden flex-1 items-center gap-1 md:flex">
          {nav.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              aria-current={active(n.href) ? "page" : undefined}
              className={cx(
                "rounded-md px-3 py-2 text-[15px] text-white/85 hover:bg-white/10 hover:text-white",
                active(n.href) && "bg-white/10 text-white",
              )}
            >
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto hidden items-center gap-2 md:flex">
          {status === "authenticated" && user ? (
            <div className="relative" ref={menuRef}>
              <button
                onClick={() => setMenu((m) => !m)}
                aria-expanded={menu}
                aria-haspopup="menu"
                className="flex items-center gap-2 rounded-md px-2.5 py-2 text-[15px] hover:bg-white/10"
              >
                <span className="grid size-7 place-items-center rounded-full bg-accent text-sm font-semibold text-primary-deep">
                  {user.full_name.charAt(0).toUpperCase()}
                </span>
                <span className="max-w-36 truncate">{user.full_name.split(" ")[0]}</span>
                <ChevronDown className="size-4 opacity-70" aria-hidden />
              </button>
              {menu && (
                <div
                  role="menu"
                  className="absolute right-0 mt-1 w-56 overflow-hidden rounded-md border border-line bg-content py-1 text-ink shadow-lg"
                >
                  <div className="border-b border-line px-3 py-2 text-xs text-muted">{user.email}</div>
                  <MenuLink href="/bookmarks" icon={<BookMarked className="size-4" />}>
                    Bookmarks
                  </MenuLink>
                  <MenuLink href="/account" icon={<UserIcon className="size-4" />}>
                    Account &amp; privacy
                  </MenuLink>
                  {can("REVIEWER") && (
                    <MenuLink href="/admin" icon={<Shield className="size-4" />}>
                      Editorial console
                    </MenuLink>
                  )}
                  <button
                    role="menuitem"
                    onClick={async () => {
                      await logout();
                      router.push("/");
                    }}
                    className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-soft"
                  >
                    <LogOut className="size-4" aria-hidden /> Sign out
                  </button>
                </div>
              )}
            </div>
          ) : status === "anonymous" ? (
            <>
              <Link href="/login" className="rounded-md px-3 py-2 text-[15px] text-white/90 hover:bg-white/10">
                Sign in
              </Link>
              <Link
                href="/register"
                className="rounded-md bg-accent px-3.5 py-2 text-[15px] font-medium text-primary-deep hover:brightness-95"
              >
                Create account
              </Link>
            </>
          ) : null}
        </div>
        <button
          className="ml-auto rounded-md p-2 hover:bg-white/10 md:hidden"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          aria-label={open ? "Close menu" : "Open menu"}
        >
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </div>
      {open && (
        <nav aria-label="Mobile" className="border-t border-white/10 bg-primary px-4 pb-4 md:hidden">
          {nav.map((n) => (
            <Link key={n.href} href={n.href} className="block rounded-md px-3 py-3 text-base hover:bg-white/10">
              {n.label}
            </Link>
          ))}
          {status === "authenticated" ? (
            <>
              <Link href="/bookmarks" className="block rounded-md px-3 py-3 text-base hover:bg-white/10">
                Bookmarks
              </Link>
              <Link href="/account" className="block rounded-md px-3 py-3 text-base hover:bg-white/10">
                Account &amp; privacy
              </Link>
              {can("REVIEWER") && (
                <Link href="/admin" className="block rounded-md px-3 py-3 text-base hover:bg-white/10">
                  Editorial console
                </Link>
              )}
              <button
                onClick={async () => {
                  await logout();
                  router.push("/");
                }}
                className="block w-full rounded-md px-3 py-3 text-left text-base hover:bg-white/10"
              >
                Sign out
              </button>
            </>
          ) : (
            <div className="mt-2 flex gap-2">
              <Link href="/login" className="flex-1 rounded-md border border-white/30 py-2.5 text-center">
                Sign in
              </Link>
              <Link href="/register" className="flex-1 rounded-md bg-accent py-2.5 text-center font-medium text-primary-deep">
                Create account
              </Link>
            </div>
          )}
        </nav>
      )}
    </header>
  );
}

function MenuLink({ href, icon, children }: { href: string; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <Link role="menuitem" href={href} className="flex items-center gap-2 px-3 py-2 text-sm hover:bg-soft">
      <span aria-hidden className="text-muted">
        {icon}
      </span>
      {children}
    </Link>
  );
}
