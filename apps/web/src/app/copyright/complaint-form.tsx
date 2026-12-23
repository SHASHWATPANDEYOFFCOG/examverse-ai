"use client";

import { useState } from "react";
import { Button, ErrorNotice, Field, inputClass, Notice } from "@/components/ui";
import { ApiError, request } from "@/lib/api";

export function ComplaintForm() {
  const [f, setF] = useState({ complainant_name: "", complainant_email: "", content_url: "", description: "", good_faith: false });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState<string | null>(null);
  const fields = error instanceof ApiError ? error.fields : {};

  if (done) {
    return (
      <Notice tone="success" title="Notice received">
        {done}
      </Notice>
    );
  }

  return (
    <form
      noValidate
      className="space-y-4 rounded-lg border border-line bg-content p-6"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError(null);
        try {
          const r = await request<{ message?: string; respond_by?: string }>("/copyright/complaints", { body: f });
          setDone(r.message ?? "We have logged your notice and will reply by e-mail.");
        } catch (err) {
          setError(err);
        } finally {
          setBusy(false);
        }
      }}
    >
      <Field label="Your name" htmlFor="cn" error={fields.complainant_name}>
        <input id="cn" value={f.complainant_name} onChange={(e) => setF({ ...f, complainant_name: e.target.value })} className={inputClass} />
      </Field>
      <Field label="E-mail for our reply" htmlFor="ce" error={fields.complainant_email}>
        <input id="ce" type="email" value={f.complainant_email} onChange={(e) => setF({ ...f, complainant_email: e.target.value })} className={inputClass} />
      </Field>
      <Field label="Link to the content" htmlFor="cu" hint="The address of the question page on ExamVerse." error={fields.content_url}>
        <input id="cu" value={f.content_url} onChange={(e) => setF({ ...f, content_url: e.target.value })} className={inputClass} placeholder="https://…/questions/…" />
      </Field>
      <Field label="What you own and why its use is not permitted" htmlFor="cd" error={fields.description}>
        <textarea id="cd" rows={5} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} className={inputClass} />
      </Field>
      <label className="flex items-start gap-3 text-sm">
        <input type="checkbox" checked={f.good_faith} onChange={(e) => setF({ ...f, good_faith: e.target.checked })} className="mt-1 size-4 accent-[#17365D]" />
        <span>I state in good faith that this use is not authorised by the rights holder, and that the information above is accurate.</span>
      </label>
      {error && !Object.keys(fields).length ? <ErrorNotice error={error} /> : null}
      <Button type="submit" busy={busy} disabled={!f.good_faith}>
        Send notice
      </Button>
    </form>
  );
}
