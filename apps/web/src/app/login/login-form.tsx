"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, ErrorNotice, Field, inputClass } from "@/components/ui";
import { useSession } from "@/lib/session";

const demo = [
  { label: "Student", email: "student@examverse.dev" },
  { label: "Reviewer", email: "reviewer@examverse.dev" },
  { label: "Admin", email: "admin@examverse.dev" },
];

export function LoginForm() {
  const { login, status } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const target = next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (status === "authenticated") router.replace(target);
  }, [status, router, target]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      router.replace(target);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-5xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-[1fr_1fr] md:py-16">
      <div className="rounded-lg border border-line bg-content p-6 sm:p-8">
        <h1 className="font-serif text-2xl font-semibold text-primary-deep">Sign in</h1>
        <p className="mt-1 text-sm text-muted">
          New here?{" "}
          <Link href="/register" className="font-medium text-primary hover:underline">
            Create an account
          </Link>
        </p>
        <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
          <Field label="E-mail" htmlFor="email">
            <input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} />
          </Field>
          <Field label="Password" htmlFor="password">
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={inputClass}
            />
          </Field>
          {error ? <ErrorNotice error={error} /> : null}
          <Button type="submit" busy={busy} className="w-full" size="lg">
            Sign in
          </Button>
        </form>
      </div>
      <aside className="self-center">
        <h2 className="font-serif text-lg font-semibold text-primary-deep">Explore with a demo account</h2>
        <p className="mt-1 text-sm text-muted">
          The demo database ships three accounts with the password <code className="rounded bg-soft px-1 py-0.5">examverse-demo</code>.
        </p>
        <ul className="mt-4 space-y-2">
          {demo.map((d) => (
            <li key={d.email}>
              <button
                type="button"
                onClick={() => {
                  setEmail(d.email);
                  setPassword("examverse-demo");
                }}
                className="flex w-full items-center justify-between rounded-md border border-line bg-content px-4 py-3 text-left hover:border-primary"
              >
                <span className="font-medium">{d.label}</span>
                <span className="text-sm text-muted">{d.email}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
