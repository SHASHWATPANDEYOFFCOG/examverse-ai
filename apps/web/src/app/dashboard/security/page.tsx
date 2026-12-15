"use client";

import { Banner, Field, Input, StatusLabel, SubmitButton } from "@examverse/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { FormError, OfflineNotice, Panel } from "@/components/forms";
import { PageContainer, PageTitle } from "@/components/layout";
import { RequireUser } from "@/components/require-user";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage } from "@/lib/api";
import { ME_KEY, type Me } from "@/lib/session";

function secretFrom(uri: string): string {
  try {
    return new URL(uri).searchParams.get("secret") ?? "";
  } catch {
    return "";
  }
}

function TotpSetup({ me }: { me: Me }) {
  const qc = useQueryClient();
  const online = useOnline();
  const [uri, setUri] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const start = useMutation({
    // Re-entering the password stops someone at an unlocked device from binding their own authenticator.
    mutationFn: () => call(() => api.POST("/api/v1/auth/totp/setup", { body: { password } })),
    onSuccess: (env) => {
      setPassword("");
      setUri(env.data.otpauth_uri);
    },
  });
  const confirm = useMutation({
    mutationFn: () => call(() => api.POST("/api/v1/auth/totp/confirm", { body: { code } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ME_KEY }),
  });

  if (me.user.totp_enabled) {
    return (
      <Panel title="Two-step sign-in">
        {confirm.isSuccess ? (
          <div className="mb-3">
            {/* Shown after the switch to the "on" view so the confirmation is still seen and announced. */}
            <Banner tone="success" title="Two-step sign-in is on." />
          </div>
        ) : null}
        <StatusLabel status="ok">On</StatusLabel>
        <p className="mt-3">Each sign-in asks for a code from your authenticator app.</p>
      </Panel>
    );
  }
  const err = start.error ?? confirm.error;
  return (
    <Panel title="Two-step sign-in">
      <div className="flex flex-col gap-4">
        <StatusLabel status={me.requires_totp_setup ? "blocked" : "neutral"}>
          {me.requires_totp_setup ? "Required for your role — not set up" : "Off"}
        </StatusLabel>
        <FormError
          message={err ? errorMessage(err, "That did not work.") : null}
          requestId={err instanceof ApiError ? err.problem.request_id : null}
        />
        {!uri ? (
          <form
            method="post"
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              start.mutate();
            }}
          >
            <p>Use an authenticator app on your phone. You will need it every time you sign in.</p>
            <Field label="Your password">
              {({ id, describedBy }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              )}
            </Field>
            <OfflineNotice />
            <SubmitButton loading={start.isPending} disabled={!online || !password} className="self-start">
              Start setup
            </SubmitButton>
          </form>
        ) : (
          <form
            method="post"
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              confirm.mutate();
            }}
          >
            <p>In your authenticator app, add an account using this setup key:</p>
            <code className="break-all rounded-sm border border-border bg-soft p-3 font-mono text-base tracking-wider">
              {secretFrom(uri)}
            </code>
            <p className="text-sm text-muted">Keep this key private. It is shown only now.</p>
            <Field label="Six-digit code from the app">
              {({ id, describedBy }) => (
                <Input
                  id={id}
                  aria-describedby={describedBy}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                />
              )}
            </Field>
            <SubmitButton loading={confirm.isPending} disabled={!online || code.length !== 6} className="self-start">
              Turn on two-step sign-in
            </SubmitButton>
          </form>
        )}
      </div>
    </Panel>
  );
}

export default function SecurityPage() {
  return (
    <RequireUser>
      {(me) => (
        <PageContainer narrow lang="en">
          <PageTitle>Sign-in security</PageTitle>
          <TotpSetup me={me} />
        </PageContainer>
      )}
    </RequireUser>
  );
}
