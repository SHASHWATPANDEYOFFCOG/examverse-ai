"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, request, type RequestOptions } from "./api";
import type { RegisterOut, Role, TokenOut, User } from "./types";

type Status = "loading" | "anonymous" | "authenticated";

const CSRF = { "X-ExamVerse-CSRF": "1" };
const rank: Record<Role, number> = { STUDENT: 1, REVIEWER: 2, ADMIN: 3 };

interface SessionValue {
  status: Status;
  user: User | null;
  can: (role: Role) => boolean;
  api: <T>(path: string, opts?: Omit<RequestOptions, "token">) => Promise<T>;
  login: (email: string, password: string) => Promise<void>;
  register: (body: Record<string, unknown>) => Promise<RegisterOut>;
  logout: () => Promise<void>;
  forget: () => void;
}

const SessionContext = createContext<SessionValue | null>(null);

// A non-secret hint that this browser holds a refresh cookie, so visitors who
// never signed in are not sent to the refresh endpoint on every page load.
const HINT = "ev:session";

function hint(on: boolean | null): boolean {
  try {
    if (on === true) localStorage.setItem(HINT, "1");
    else if (on === false) localStorage.removeItem(HINT);
    return localStorage.getItem(HINT) === "1";
  } catch {
    return true;
  }
}

function expiry(token: string): number {
  try {
    const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const claims = JSON.parse(atob(part.padEnd(part.length + ((4 - (part.length % 4)) % 4), "=")));
    return Number(claims.exp) * 1000;
  } catch {
    return Date.now() + 60_000;
  }
}

// The access token lives in memory only. On load and shortly before it
// expires, the HttpOnly refresh cookie is exchanged for a new one; the CSRF
// header proves the request came from this application.
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<User | null>(null);
  const [exp, setExp] = useState(0);
  const tokenRef = useRef<string | null>(null);
  const refreshing = useRef<Promise<string | null> | null>(null);

  const accept = useCallback((reply: TokenOut | null) => {
    tokenRef.current = reply?.access_token ?? null;
    setUser(reply?.user ?? null);
    setExp(reply ? expiry(reply.access_token) : 0);
    setStatus(reply ? "authenticated" : "anonymous");
    hint(!!reply);
  }, []);

  const refresh = useCallback(() => {
    if (!refreshing.current) {
      refreshing.current = request<TokenOut>("/auth/refresh", { method: "POST", headers: CSRF })
        .catch(() => null)
        .then((r) => {
          accept(r);
          refreshing.current = null;
          return r?.access_token ?? null;
        });
    }
    return refreshing.current;
  }, [accept]);

  useEffect(() => {
    if (hint(null)) void refresh();
    else queueMicrotask(() => setStatus("anonymous"));
  }, [refresh]);

  useEffect(() => {
    if (!exp) return;
    const id = setTimeout(() => void refresh(), Math.max(5_000, exp - Date.now() - 60_000));
    return () => clearTimeout(id);
  }, [exp, refresh]);

  const api = useCallback(
    async <T,>(path: string, opts: Omit<RequestOptions, "token"> = {}): Promise<T> => {
      if (refreshing.current) await refreshing.current;
      try {
        return await request<T>(path, { ...opts, token: tokenRef.current });
      } catch (e) {
        if (e instanceof ApiError && e.status === 401 && tokenRef.current) {
          const t = await refresh();
          if (t) return request<T>(path, { ...opts, token: t });
        }
        throw e;
      }
    },
    [refresh],
  );

  const login = useCallback(
    async (email: string, password: string) => {
      accept(await request<TokenOut>("/auth/login", { body: { email, password } }));
      queryClient.clear();
    },
    [accept, queryClient],
  );

  const register = useCallback(
    async (body: Record<string, unknown>) => {
      const r = await request<RegisterOut>("/auth/register", { body });
      if (r.access_token && r.user) accept({ access_token: r.access_token, user: r.user });
      return r;
    },
    [accept],
  );

  const forget = useCallback(() => {
    accept(null);
    queryClient.clear();
  }, [accept, queryClient]);

  const logout = useCallback(async () => {
    try {
      await request("/auth/logout", { method: "POST", headers: CSRF, token: tokenRef.current });
    } finally {
      forget();
      try {
        sessionStorage.clear();
        Object.keys(localStorage)
          .filter((k) => k.startsWith("ev:"))
          .forEach((k) => localStorage.removeItem(k));
      } catch {
        /* storage may be unavailable */
      }
    }
  }, [forget]);

  const can = useCallback((role: Role) => !!user && rank[user.role] >= rank[role], [user]);

  const value = useMemo(
    () => ({ status, user, can, api, login, register, logout, forget }),
    [status, user, can, api, login, register, logout, forget],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const v = useContext(SessionContext);
  if (!v) throw new Error("useSession outside SessionProvider");
  return v;
}
