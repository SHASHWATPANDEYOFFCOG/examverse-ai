"use client";

import { Banner, Button, EmptyState, ErrorState, Field, Input, Select, Skeleton, StatusLabel } from "@examverse/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { AdminShell } from "@/components/admin-shell";
import { FormError, Panel } from "@/components/forms";
import { api, ApiError, call, errorMessage, type Schemas } from "@/lib/api";
import type { Me } from "@/lib/session";

type AdminUser = Schemas["AdminUserOut"];
const ROLES = ["STUDENT", "GUARDIAN", "QUESTION_REVIEWER", "CONTENT_MANAGER", "ADMIN", "SUPER_ADMIN"] as const;

function UserRow({ user, me }: { user: AdminUser; me: Me }) {
  const qc = useQueryClient();
  const [role, setRole] = useState<(typeof ROLES)[number]>("QUESTION_REVIEWER");
  const [reason, setReason] = useState("");
  const isSelf = user.id === me.user.id;
  const roleChange = useMutation({
    mutationFn: (action: "GRANT" | "REVOKE") =>
      call(() =>
        api.POST("/api/v1/admin/users/{user_id}/roles", {
          params: { path: { user_id: user.id } },
          body: { role, action },
        }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-users"] }),
  });
  const suspend = useMutation({
    mutationFn: () =>
      call(() =>
        api.POST("/api/v1/admin/users/{user_id}/suspend", { params: { path: { user_id: user.id } }, body: { reason } }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-users"] }),
  });
  const err = roleChange.error ?? suspend.error;
  return (
    <li className="flex flex-col gap-3 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <p className="font-semibold">{user.display_name}</p>
          <p className="text-sm text-muted">{user.email}</p>
        </div>
        <StatusLabel
          status={
            user.account_state === "SUSPENDED" ? "blocked" : user.account_state.startsWith("ACTIVE") ? "ok" : "pending"
          }
        >
          {user.account_state.replaceAll("_", " ").toLowerCase()}
        </StatusLabel>
      </div>
      <p className="text-sm">
        Roles: {user.roles.length ? user.roles.join(", ") : "none"} · Age band: {user.age_band.toLowerCase()}
      </p>
      {isSelf ? (
        <p className="text-sm text-muted">You cannot change your own roles or suspend yourself.</p>
      ) : (
        <div className="flex flex-col gap-3 md:flex-row md:items-end">
          <Field label="Role">
            {({ id }) => (
              <Select id={id} value={role} onChange={(e) => setRole(e.target.value as typeof role)}>
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r.replaceAll("_", " ").toLowerCase()}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => roleChange.mutate("GRANT")}
              disabled={roleChange.isPending}
            >
              Grant
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => roleChange.mutate("REVOKE")}
              disabled={roleChange.isPending}
            >
              Revoke
            </Button>
          </div>
          <Field label="Suspension reason">
            {({ id }) => <Input id={id} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />}
          </Field>
          <Button
            variant="danger"
            size="sm"
            onClick={() => suspend.mutate()}
            disabled={reason.trim().length < 3 || suspend.isPending || user.account_state === "SUSPENDED"}
          >
            Suspend
          </Button>
        </div>
      )}
      <FormError
        message={err ? errorMessage(err, "The change was refused.") : null}
        requestId={err instanceof ApiError ? err.problem.request_id : null}
      />
      {roleChange.isSuccess || suspend.isSuccess ? (
        <Banner tone="success" title="Saved. The user's sessions were ended so the change applies at once." />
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
  return (
    <Panel>
      <form
        className="mb-4 flex flex-col gap-3 md:flex-row md:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          setSearch(email.trim() || null);
        }}
      >
        <Field label="Find by exact email address">
          {({ id }) => <Input id={id} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />}
        </Field>
        <Button type="submit" variant="secondary">
          Search
        </Button>
      </form>
      {q.isPending ? <Skeleton className="h-32 w-full" /> : null}
      {q.isError ? (
        <ErrorState
          message={errorMessage(q.error, "Could not load users.")}
          requestId={q.error instanceof ApiError ? q.error.problem.request_id : null}
          onRetry={() => void q.refetch()}
        />
      ) : null}
      {q.data && q.data.data.length === 0 ? <EmptyState title="No matching users" /> : null}
      {q.data && q.data.data.length > 0 ? (
        <ul className="divide-y divide-border border-y border-border">
          {q.data.data.map((u) => (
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
