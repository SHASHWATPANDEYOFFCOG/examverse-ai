"use client";

import Link from "next/link";
import { useState } from "react";
import { Button, Container, ErrorNotice, Loading, Notice } from "@/components/ui";
import { request } from "@/lib/api";
import { useApi } from "@/lib/hooks";

interface ConsentRequest {
  child_name: string;
  guardian_name: string;
  status: string;
  expired: boolean;
  notice_version: string;
}

export function Consent({ token }: { token: string }) {
  const info = useApi<ConsentRequest>(`/guardian/consent/${token}`);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState<"yes" | "no" | null>(null);

  const decide = async (approve: boolean) => {
    setBusy(approve ? "yes" : "no");
    setError(null);
    try {
      const r = await request<{ status: string }>(`/guardian/consent/${token}`, { body: { approve } });
      setDone(r.status);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };

  return (
    <Container className="max-w-xl">
      <div className="rounded-lg border border-line bg-content p-6 sm:p-8">
        <h1 className="font-serif text-2xl font-semibold text-primary-deep">Parent or guardian approval</h1>
        {info.isLoading && <div className="mt-6"><Loading rows={2} /></div>}
        {info.error && <div className="mt-6"><ErrorNotice error={info.error} /></div>}
        {info.data && !done && (
          <div className="mt-4 space-y-4">
            <p>
              Hello {info.data.guardian_name}. <strong>{info.data.child_name}</strong> has asked to create an ExamVerse AI
              account to practise previous-year questions and take mock tests.
            </p>
            <ul className="list-disc space-y-1 pl-5 text-sm text-muted">
              <li>We store their name, e-mail, date of birth, answers and scores to run the account.</li>
              <li>No advertising, no behavioural tracking, and no profiling for any purpose other than their own study analytics.</li>
              <li>You or they can download or erase the account at any time from Account &amp; privacy.</li>
            </ul>
            <p className="text-sm">
              Please read the{" "}
              <Link href="/privacy" target="_blank" className="font-medium text-primary underline">
                privacy notice (version {info.data.notice_version})
              </Link>{" "}
              before deciding.
            </p>
            {info.data.expired ? (
              <Notice tone="warning" title="This link has expired">Ask them to register again to send a new request.</Notice>
            ) : info.data.status !== "PENDING" ? (
              <Notice tone="info" title="Already decided">This request was {info.data.status.toLowerCase()}.</Notice>
            ) : (
              <div className="flex flex-wrap gap-2 pt-2">
                <Button onClick={() => decide(true)} busy={busy === "yes"} disabled={!!busy}>
                  Approve the account
                </Button>
                <Button variant="danger" onClick={() => decide(false)} busy={busy === "no"} disabled={!!busy}>
                  Decline
                </Button>
              </div>
            )}
            {error ? <ErrorNotice error={error} /> : null}
          </div>
        )}
        {done && (
          <div className="mt-6">
            <Notice tone={done === "GRANTED" ? "success" : "info"} title={done === "GRANTED" ? "Approved" : "Declined"}>
              {done === "GRANTED"
                ? "Thank you. The account is now active and they can sign in."
                : "The account will not be activated, and its data will not be used."}
            </Notice>
          </div>
        )}
      </div>
    </Container>
  );
}
