"use client";

import { Banner, Button, ConfirmDialog, Field, Input, Select, StatusLabel, SubmitButton } from "@examverse/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { AdminShell } from "@/components/admin-shell";
import { OfflineNotice, Panel } from "@/components/forms";
import { QueryState } from "@/components/query-state";
import { useOnline } from "@/components/shell";
import { api, ApiError, call, errorMessage, type Schemas } from "@/lib/api";
import { accountStateLabel, ageBandLabel, roleLabel } from "@/lib/labels";
import type { Me } from "@/lib/session";

type AdminUser = Schemas["AdminUserOut"];
const ROLES = ["STUDENT", "GUARDIAN", "QUESTION_REVIEWER", "CONTENT_MANAGER", "ADMIN", "SUPER_ADMIN"] as const;
type Role = (typeof ROLES)[number];

type Action = { kind: "GRANT" | "REVOKE"; role: Role } | { kind: "SUSPEND" } | { kind: "TOTP_RESET" };

function describe(action: Action, user: AdminUser): { title: string; body: string; confirm: string; reason: boolean } {
  const name = user.display_name;
  switch (action.kind) {
    case "GRANT":
      return {
        title: `Give ${name} the ${roleLabel(action.role).toLowerCase()} role?`,
        body: "Their sessions end now, so the new role applies at their next sign-in. The change is recorded in the audit log.",
        confirm: "Give role",
        reason: false,
      };
    case "REVOKE":
      return {
        title: `Remove the ${roleLabel(action.role).toLowerCase()} role from ${name}?`,
        body: "Their sessions end now and the role stops working immediately. The change is recorded in the audit log.",
        confirm: "Remove role",
        reason: false,
      };
    case "SUSPEND":
      return {
        title: `Suspend ${name}?`,
        body: "They are signed out everywhere and cannot sign in until the account is restored. The reason is kept in the audit log.",
        confirm: "Suspend account",
        reason: true,
      };
    case "TOTP_RESET":
      return {
        title: `Turn off two-step sign-in for ${name}?`,
        body: "Only do this after confirming who they are, for example when they lost their phone. They are signed out everywhere and must set it up again (staff must before using staff tools).",
        confirm: "Turn off two-step sign-in",
        reason: true,
      };
  }
}

function UserRow({ user, me }: { user: AdminUser; me: Me }) {
  const qc = useQueryClient();
  const online = useOnline();
  const [role, setRole] = useState<Role>("QUESTION_REVIEWER");
  const [action, setAction] = useState<Action | null>(null);
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const isSelf = user.id === me.user.id;

  const change = useMutation({
    mutationFn: (a: Action) => {
      const path = { params: { path: { user_id: user.id } } };
      const base = { password, version: user.version };
      if (a.kind === "GRANT" || a.kind === "REVOKE")
        return call(() =>
          api.POST("/api/v1/admin/users/{user_id}/roles", { ...path, body: { ...base, role: a.role, action: a.kind } }),
        );
      if (a.kind === "SUSPEND")
        return call(() => api.POST("/api/v1/admin/users/{user_id}/suspend", { ...path, body: { ...base, reason } }));
      return call(() => api.POST("/api/v1/admin/users/{user_id}/totp-reset", { ...path, body: { ...base, reason } }));
    },
    onSuccess: () => {
      setDone(
        action?.kind === "TOTP_RESET"
          ? "Two-step sign-in is off for this account and its sessions were ended."
          : "Saved. The user's sessions were ended so the change applies at once.",
      );
      closeDialog();
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
    },
  });

  function openDialog(a: Action) {
    change.reset();
    setDone(null);
    setPassword("");
    setReason("");
    setAction(a);
  }
  function closeDialog() {
    setAction(null);
    setPassword("");
    setReason("");
  }

  const text = action ? describe(action, user) : null;
  const blocked = !online
    ? "You are offline. Reconnect to do this."
    : !password
      ? "Enter your password to continue."
      : text?.reason && reason.trim().length < 3
        ? "Give a reason of at least 3 characters."
        : null;
  const suspended = user.account_state === "SUSPENDED";

  return (
    <li className="flex flex-col gap-3 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <p className="font-semibold">{user.display_name}</p>
          <p className="text-sm text-muted">{user.email}</p>
        </div>
        <StatusLabel status={suspended ? "blocked" : user.account_state.startsWith("ACTIVE") ? "ok" : "pending"}>
          {accountStateLabel(user.account_state)}
        </StatusLabel>
      </div>
      <p className="text-sm">
        Roles: {user.roles.length ? user.roles.map(roleLabel).join(", ") : "none"} · Age: {ageBandLabel(user.age_band)}{" "}
        · Two-step sign-in: {user.totp_enabled ? "on" : "off"}
      </p>
      {isSelf ? (
        <p className="text-sm text-muted">You cannot change your own roles or suspend yourself.</p>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-3 md:flex-row md:items-end">
            <div className="md:w-64">
              <Field label="Role">
                {({ id }) => (
                  <Select id={id} value={role} onChange={(e) => setRole(e.target.value as Role)}>
                    {ROLES.map((r) => (
                      <option key={r} value={r}>
                        {roleLabel(r)}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={!online}
                onClick={() => openDialog({ kind: "GRANT", role })}
              >
                Give role<span className="sr-only"> to {user.display_name}</span>
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={!online}
                onClick={() => openDialog({ kind: "REVOKE", role })}
              >
                Remove role<span className="sr-only"> from {user.display_name}</span>
              </Button>
              {user.totp_enabled ? (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!online}
                  onClick={() => openDialog({ kind: "TOTP_RESET" })}
                >
                  Reset two-step sign-in<span className="sr-only"> for {user.display_name}</span>
                </Button>
              ) : null}
              <Button
                variant="danger"
                size="sm"
                disabled={!online || suspended}
                onClick={() => openDialog({ kind: "SUSPEND" })}
              >
                Suspend<span className="sr-only"> {user.display_name}</span>
              </Button>
            </div>
          </div>
          <OfflineNotice />
        </div>
      )}
      {done ? <Banner tone="success" title={done} /> : null}
      {action && text ? (
        <ConfirmDialog
          open
          onOpenChange={(open) => {
            if (!open && !change.isPending) closeDialog();
          }}
          title={text.title}
          description={text.body}
          confirmLabel={text.confirm}
          cancelLabel="Cancel"
          tone={action.kind === "GRANT" ? "primary" : "danger"}
          pending={change.isPending}
          pendingLabel="Saving…"
          confirmBlockedReason={blocked}
          error={
            change.error
              ? `${errorMessage(change.error, "The change was refused.")}${
                  change.error instanceof ApiError && change.error.problem.request_id
                    ? ` (reference ${change.error.problem.request_id})`
                    : ""
                }`
              : null
          }
          onConfirm={() => change.mutate(action)}
        >
          {text.reason ? (
            <Field label="Reason (kept in the audit log)">
              {({ id }) => (
                <Input id={id} value={reason} maxLength={500} autoFocus onChange={(e) => setReason(e.target.value)} />
              )}
            </Field>
          ) : null}
          <Field label="Your password" hint="Changes to accounts need your password again.">
            {({ id, describedBy }) => (
              <Input
                id={id}
                aria-describedby={describedBy}
                type="password"
                autoComplete="current-password"
                autoFocus={!text.reason}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            )}
          </Field>
        </ConfirmDialog>
      ) : null}
    </li>
  );
}

function Users({ me }: { me: Me }) {
  const [email, setEmail] = useState("");
  const [search, setSearch] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["admin-users", search],
    queryFn: () =>
      call(() =>
        api.GET("/api/v1/admin/users", { params: { query: search ? { email: search, limit: 20 } : { limit: 20 } } }),
      ),
  });
  const rows = q.data?.data ?? [];
  return (
    <Panel>
      <form
        method="post"
        className="mb-4 flex flex-col gap-3 md:flex-row md:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setSearch(email.trim() || null);
        }}
      >
        <div className="md:flex-1">
          <Field label="Find by exact email address">
            {({ id }) => <Input id={id} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
        </div>
        <SubmitButton variant="secondary">Search</SubmitButton>
      </form>
      <QueryState
        q={q}
        empty={q.isSuccess && rows.length === 0}
        emptyTitle="No matching users"
        errorFallback="Could not load users."
        skeletonClassName="h-32 w-full"
      />
      {rows.length > 0 ? (
        <ul className="divide-y divide-border border-y border-border">
          {rows.map((u) => (
            <UserRow key={u.id} user={u} me={me} />
          ))}
        </ul>
      ) : null}
      {q.data?.meta.has_more ? (
        <p className="mt-3 text-sm text-muted">Showing the newest 20. Search by email to find others.</p>
      ) : null}
    </Panel>
  );
}

export default function AdminUsersPage() {
  return <AdminShell title="Users">{(me) => <Users me={me} />}</AdminShell>;
}
