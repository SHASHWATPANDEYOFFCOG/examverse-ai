"use client";

import { Download, ShieldAlert } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Gate } from "@/components/gate";
import { Button, Card, Container, ErrorNotice, Field, inputClass, PageHeader, Section } from "@/components/ui";
import { useSession } from "@/lib/session";

export default function Page() {
  return (
    <Gate>
      <Account />
    </Gate>
  );
}

function Account() {
  const { user, api, forget } = useSession();
  const router = useRouter();
  const [busy, setBusy] = useState<"export" | "erase" | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [confirm, setConfirm] = useState("");

  const exportData = async () => {
    setBusy("export");
    setError(null);
    try {
      const data = await api<unknown>("/me/data");
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "examverse-my-data.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };

  const erase = async () => {
    setBusy("erase");
    setError(null);
    try {
      await api("/me", { method: "DELETE" });
      try {
        localStorage.clear();
        sessionStorage.clear();
      } catch {
        /* ignore */
      }
      forget();
      router.replace("/");
    } catch (e) {
      setError(e);
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader title="Account and privacy" description="Your data, your choice: download everything we hold, or erase the account." />
      <Container className="max-w-3xl space-y-8">
        <Section title="Profile">
          <Card className="p-5">
            <dl className="grid gap-4 sm:grid-cols-3">
              <div><dt className="text-sm text-muted">Name</dt><dd className="font-medium">{user?.full_name}</dd></div>
              <div><dt className="text-sm text-muted">E-mail</dt><dd className="font-medium break-all">{user?.email}</dd></div>
              <div><dt className="text-sm text-muted">Role</dt><dd className="font-medium capitalize">{user?.role.toLowerCase()}</dd></div>
            </dl>
          </Card>
        </Section>
        {error ? <ErrorNotice error={error} /> : null}
        <Section title="Download your data" description="Profile, consent records, bookmarks, attempts with scores, and the list of your uploads, as JSON.">
          <Button variant="secondary" onClick={exportData} busy={busy === "export"}>
            <Download className="size-4" aria-hidden /> Download my data
          </Button>
        </Section>
        <Section title="Erase account">
          <Card className="space-y-4 border-error/30 p-5">
            <p className="flex items-start gap-2 text-sm">
              <ShieldAlert className="mt-0.5 size-4 shrink-0 text-error" aria-hidden />
              Erasing removes your name, e-mail and date of birth, deletes your uploads and private questions, and signs
              you out everywhere. Anonymous scores remain only inside aggregate statistics. This cannot be undone.
            </p>
            <Field label="Type ERASE to confirm" htmlFor="confirm">
              <input id="confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} className={`${inputClass} max-w-xs`} autoComplete="off" />
            </Field>
            <Button variant="danger" onClick={erase} disabled={confirm !== "ERASE"} busy={busy === "erase"}>
              Erase my account
            </Button>
          </Card>
        </Section>
      </Container>
    </>
  );
}
