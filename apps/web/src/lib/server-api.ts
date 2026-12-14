import "server-only";

/** Server-side reads of public API endpoints (no cookies forwarded). */
const API_ORIGIN = process.env.EXAMVERSE_API_ORIGIN ?? "http://127.0.0.1:8000";

export async function publicGet<T>(
  path: string,
): Promise<{ ok: true; data: T } | { ok: false; status: number; requestId: string | null }> {
  try {
    const r = await fetch(`${API_ORIGIN}${path}`, { cache: "no-store", headers: { accept: "application/json" } });
    if (!r.ok) return { ok: false, status: r.status, requestId: r.headers.get("x-request-id") };
    const body = (await r.json()) as { data: T };
    return { ok: true, data: body.data };
  } catch {
    return { ok: false, status: 503, requestId: null };
  }
}
