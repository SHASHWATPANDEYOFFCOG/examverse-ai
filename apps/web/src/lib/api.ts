"use client";

import { ApiError, createApiClient, unwrap, type components } from "@examverse/api-client";

export const api = createApiClient("");
export { ApiError };
export type Schemas = components["schemas"];

let refreshing: Promise<boolean> | null = null;

/** One refresh at a time: parallel 401s share it, so the refresh token is never presented twice (which the server
 * treats as theft and revokes the session). */
async function refreshOnce(): Promise<boolean> {
  refreshing ??= api
    .POST("/api/v1/auth/refresh")
    .then((r) => r.response.ok)
    .catch(() => false)
    .finally(() => {
      setTimeout(() => (refreshing = null), 0);
    });
  return refreshing;
}

/** Call the API; on an expired access token, refresh the session once and retry. */
export async function call<T>(fn: () => Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const first = await fn();
  if (first.response.status === 401 && (first.error as { code?: string } | undefined)?.code === "unauthenticated") {
    if (await refreshOnce()) return unwrap(await fn());
  }
  return unwrap(first);
}

export function fieldErrors(err: unknown): Record<string, string> {
  if (!(err instanceof ApiError) || !err.problem.errors) return {};
  const out: Record<string, string> = {};
  for (const e of err.problem.errors) {
    const key = e.field.split(".").pop() ?? e.field;
    out[key] ??= e.message;
  }
  return out;
}

export function errorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.problem.detail ?? err.problem.errors?.[0]?.message ?? fallback;
  if (err instanceof TypeError) return "The service could not be reached. Check your connection and try again.";
  return fallback;
}
