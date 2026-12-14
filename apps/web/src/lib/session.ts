"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { api, ApiError, call, type Schemas } from "./api";

export type Me = Schemas["MeOut"];

export const ME_KEY = ["auth", "me"] as const;

/** Current user, or null when signed out. Errors other than 401 surface as query errors. */
export function useMe() {
  return useQuery<Me | null>({
    queryKey: ME_KEY,
    queryFn: async () => {
      try {
        const env = await call(() => api.GET("/api/v1/auth/me"));
        return env.data;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) return null;
        throw err;
      }
    },
    staleTime: 30_000,
    retry: (count, err) => !(err instanceof ApiError) && count < 2,
  });
}

export function hasRole(me: Me | null | undefined, ...roles: string[]): boolean {
  return Boolean(me && me.roles.some((r) => roles.includes(r)));
}

export function useSignOut() {
  const qc = useQueryClient();
  const router = useRouter();
  return useMutation({
    mutationFn: async () => {
      await api.POST("/api/v1/auth/logout");
    },
    onSettled: async () => {
      qc.clear();
      // Nothing sensitive is kept client-side in M1, but clear storage in case later features add any.
      try {
        sessionStorage.clear();
        localStorage.removeItem("ev_prefs");
        if ("caches" in window) for (const k of await caches.keys()) await caches.delete(k);
      } catch {
        /* storage may be unavailable (private mode) */
      }
      router.replace("/login");
      router.refresh();
    },
  });
}
