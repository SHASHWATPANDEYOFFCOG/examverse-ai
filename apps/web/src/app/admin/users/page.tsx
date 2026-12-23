"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Gate } from "@/components/gate";
import { Badge, ErrorNotice, inputClass, Loading, Table, Td, Th } from "@/components/ui";
import { qs } from "@/lib/api";
import { date } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";

interface UserRow { id: string; email: string; full_name: string; role: string; status: string; created_at: string }

export default function Page() {
  return (
    <Gate role="ADMIN">
      <Users />
    </Gate>
  );
}

function Users() {
  const { api, user: me } = useSession();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    const t = setTimeout(() => setTerm(q.trim()), 250);
    return () => clearTimeout(t);
  }, [q]);
  const path = `/admin/users${qs({ q: term })}`;
  const users = useApi<UserRow[]>(path, { auth: true, placeholderData: (p) => p });

  const setRole = async (id: string, role: string) => {
    setError(null);
    try {
      await api(`/admin/users/${id}/role?role=${role}`, { method: "PUT" });
      qc.invalidateQueries({ queryKey: [path] });
    } catch (e) {
      setError(e);
    }
  };

  return (
    <div className="space-y-4">
      <label htmlFor="uq" className="sr-only">Search users</label>
      <input id="uq" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or e-mail" className={`${inputClass} max-w-sm`} />
      {error ? <ErrorNotice error={error} /> : null}
      {users.isLoading && <Loading rows={3} />}
      {users.data && (
        <Table>
          <thead><tr><Th>User</Th><Th>Status</Th><Th className="hidden sm:table-cell">Joined</Th><Th>Role</Th></tr></thead>
          <tbody>
            {users.data.map((u) => (
              <tr key={u.id}>
                <Td><span className="font-medium">{u.full_name}</span><span className="block break-all text-xs text-muted">{u.email}</span></Td>
                <Td><Badge tone={u.status === "ACTIVE" ? "success" : u.status === "PENDING_GUARDIAN_CONSENT" ? "warning" : "neutral"}>{u.status.replaceAll("_", " ").toLowerCase()}</Badge></Td>
                <Td className="hidden text-muted sm:table-cell">{date(u.created_at)}</Td>
                <Td>
                  <label htmlFor={`role-${u.id}`} className="sr-only">Role for {u.full_name}</label>
                  <select id={`role-${u.id}`} value={u.role} disabled={u.id === me?.id} onChange={(e) => setRole(u.id, e.target.value)} className={`${inputClass} h-9 w-36 py-0`}>
                    <option value="STUDENT">Student</option>
                    <option value="REVIEWER">Reviewer</option>
                    <option value="ADMIN">Admin</option>
                  </select>
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
