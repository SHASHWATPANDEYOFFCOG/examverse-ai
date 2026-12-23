"use client";

import { useQuery, type UseQueryOptions } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useSession } from "./session";
import type { Role } from "./types";

/** GET an API path. Waits for the session to settle so personalised fields
 * (bookmarks, private questions) are always included when signed in. */
export function useApi<T>(
  path: string | null,
  opts: Omit<UseQueryOptions<T>, "queryKey" | "queryFn"> & { auth?: boolean } = {},
) {
  const { api, status } = useSession();
  const { auth, ...rest } = opts;
  return useQuery<T>({
    queryKey: [path, status === "authenticated"],
    queryFn: ({ signal }) => api<T>(path as string, { signal }),
    ...rest,
    enabled: !!path && status !== "loading" && (!auth || status === "authenticated") && (rest.enabled ?? true),
  });
}

/** Redirect to sign-in when the page needs an account (or a role). */
export function useRequireAuth(role?: Role) {
  const { status, can } = useSession();
  const router = useRouter();
  useEffect(() => {
    if (status === "anonymous") {
      router.replace(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
    }
  }, [status, router]);
  return { ready: status === "authenticated" && (!role || can(role)), forbidden: status === "authenticated" && !!role && !can(role), status };
}
