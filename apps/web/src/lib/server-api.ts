import "server-only";

import type { components } from "@examverse/api-client";

/** Server-side reads of public API endpoints (no cookies forwarded). */
const API_ORIGIN = process.env.EXAMVERSE_API_ORIGIN ?? "http://127.0.0.1:8000";

export type Schemas = components["schemas"];
export type PublicResult<T> = { ok: true; data: T } | { ok: false; status: number; requestId: string | null };
export interface PageMeta {
  next_cursor?: string | null;
  has_more?: boolean;
}

async function getJson<B>(
  path: string,
): Promise<{ ok: true; body: B } | { ok: false; status: number; requestId: string | null }> {
  try {
    const r = await fetch(`${API_ORIGIN}${path}`, { cache: "no-store", headers: { accept: "application/json" } });
    if (!r.ok) return { ok: false, status: r.status, requestId: r.headers.get("x-request-id") };
    return { ok: true, body: (await r.json()) as B };
  } catch {
    return { ok: false, status: 503, requestId: null };
  }
}

export async function publicGet<T>(path: string): Promise<PublicResult<T>> {
  const r = await getJson<{ data: T }>(path);
  return r.ok ? { ok: true, data: r.body.data } : r;
}

/** A cursor-paged list: the rows and the cursor of the next page, if any. */
export async function publicPage<T>(path: string): Promise<PublicResult<{ rows: T[]; next: string | null }>> {
  const r = await getJson<{ data: T[]; meta: PageMeta }>(path);
  if (!r.ok) return r;
  return {
    ok: true,
    data: { rows: r.body.data, next: r.body.meta.has_more ? (r.body.meta.next_cursor ?? null) : null },
  };
}

/** Build a query string from defined values only, in a stable order. */
export function query(params: Record<string, string | number | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
}

/** One value of a Next.js searchParams entry, trimmed and length-limited (URLs are untrusted input). */
export function param(value: string | string[] | undefined, max = 100): string | undefined {
  const v = Array.isArray(value) ? value[0] : value;
  const t = v?.trim();
  return t ? t.slice(0, max) : undefined;
}
