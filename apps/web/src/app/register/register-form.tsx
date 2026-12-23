"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { Button, ErrorNotice, Field, inputClass, Notice } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useSession } from "@/lib/session";

function ageOn(dob: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dob)) return null;
  const d = new Date(dob + "T00:00:00");
  const t = new Date();
  let age = t.getFullYear() - d.getFullYear();
  if (t.getMonth() < d.getMonth() || (t.getMonth() === d.getMonth() && t.getDate() < d.getDate())) age--;
  return age;
}

export function RegisterForm() {
  const { register } = useSession();
  const router = useRouter();
  const [f, setF] = useState({
    full_name: "",
    email: "",
    password: "",
    date_of_birth: "",
    guardian_name: "",
    guardian_email: "",
    accept_notice: false,
  });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<string | null>(null);
  const age = useMemo(() => ageOn(f.date_of_birth), [f.date_of_birth]);
  const minor = age !== null && age < 18;
  const fields = error instanceof ApiError ? error.fields : {};

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await register({
        ...f,
        guardian_name: minor ? f.guardian_name : null,
        guardian_email: minor ? f.guardian_email : null,
      });
      if (r.access_token) router.replace("/dashboard");
      else setPending(r.message);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  if (pending) {
    return (
      <div className="mx-auto max-w-lg px-4 py-16">
        <Notice tone="success" title="Almost there">
          {pending}
        </Notice>
        <p className="mt-4 text-sm text-muted">
          The approval link is valid for seven days. Once approved, you can{" "}
          <Link href="/login" className="font-medium text-primary hover:underline">
            sign in
          </Link>
          .
        </p>
      </div>
    );
  }

  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setF((s) => ({ ...s, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));

  return (
    <div className="mx-auto max-w-xl px-4 py-12 sm:px-6">
      <div className="rounded-lg border border-line bg-content p-6 sm:p-8">
        <h1 className="font-serif text-2xl font-semibold text-primary-deep">Create your account</h1>
        <p className="mt-1 text-sm text-muted">
          Already registered?{" "}
          <Link href="/login" className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </p>
        <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
          <Field label="Full name" htmlFor="full_name" error={fields.full_name}>
            <input id="full_name" autoComplete="name" value={f.full_name} onChange={set("full_name")} className={inputClass} required />
          </Field>
          <Field label="E-mail" htmlFor="email" error={fields.email}>
            <input id="email" type="email" autoComplete="email" value={f.email} onChange={set("email")} className={inputClass} required />
          </Field>
          <Field label="Password" htmlFor="password" hint="At least 10 characters." error={fields.password}>
            <input id="password" type="password" autoComplete="new-password" value={f.password} onChange={set("password")} className={inputClass} required />
          </Field>
          <Field
            label="Date of birth"
            htmlFor="dob"
            hint="Needed because accounts for under-18s require a parent or guardian's approval (DPDP Act 2023)."
            error={fields.date_of_birth}
          >
            <input id="dob" type="date" value={f.date_of_birth} onChange={set("date_of_birth")} className={inputClass} required />
          </Field>
          {minor && (
            <fieldset className="space-y-4 rounded-md border border-accent/50 bg-accent-soft/50 p-4">
              <legend className="px-1 text-sm font-semibold text-accent-ink">Parent or guardian</legend>
              <p className="text-sm">
                You are under 18, so we will e-mail your parent or guardian to approve the account. Nothing is used
                until they agree.
              </p>
              <Field label="Their name" htmlFor="guardian_name" error={fields.guardian_name}>
                <input id="guardian_name" value={f.guardian_name} onChange={set("guardian_name")} className={inputClass} required />
              </Field>
              <Field label="Their e-mail" htmlFor="guardian_email" error={fields.guardian_email}>
                <input id="guardian_email" type="email" value={f.guardian_email} onChange={set("guardian_email")} className={inputClass} required />
              </Field>
            </fieldset>
          )}
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" checked={f.accept_notice} onChange={set("accept_notice")} className="mt-1 size-4 accent-[#17365D]" />
            <span>
              I have read the{" "}
              <Link href="/privacy" target="_blank" className="font-medium text-primary underline">
                privacy notice
              </Link>{" "}
              and agree to my data being used to run my account, practice and mock tests.
            </span>
          </label>
          {error && !Object.keys(fields).length ? <ErrorNotice error={error} /> : null}
          <Button type="submit" busy={busy} disabled={!f.accept_notice} className="w-full" size="lg">
            Create account
          </Button>
        </form>
      </div>
    </div>
  );
}
