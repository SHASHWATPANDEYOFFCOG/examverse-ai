// Thin client for the ExamVerse REST API. Errors arrive as RFC 9457 problem
// documents and are surfaced as ApiError with the server's title and detail.

export class ApiError extends Error {
  readonly status: number;
  readonly title: string;
  readonly detail?: string;
  readonly body: Record<string, unknown>;

  constructor(status: number, body: Record<string, unknown>) {
    const title = String(body.title ?? (status === 0 ? "Service unreachable" : `Request failed (${status})`));
    const detail = typeof body.detail === "string" ? body.detail : undefined;
    super(detail ? `${title}: ${detail}` : title);
    this.status = status;
    this.title = title;
    this.detail = detail;
    this.body = body;
  }

  /** Field-level messages from a 422 validation problem. */
  get fields(): Record<string, string> {
    const errors = this.body.errors;
    const out: Record<string, string> = {};
    if (Array.isArray(errors)) {
      for (const e of errors as { loc?: unknown[]; msg?: string }[]) {
        const key = String(e.loc?.[e.loc.length - 1] ?? "form");
        out[key] = String(e.msg ?? "Invalid value").replace(/^Value error, /, "");
      }
    }
    return out;
  }
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  token?: string | null;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", ...opts.headers };
  let body: BodyInit | undefined;
  if (opts.body instanceof FormData) {
    body = opts.body;
  } else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  if (opts.token) headers.Authorization = `Bearer ${opts.token}`;
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, {
      method: opts.method ?? (body ? "POST" : "GET"),
      headers,
      body,
      credentials: "same-origin",
      cache: "no-store",
      signal: opts.signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, { title: "Service unreachable", detail: "Check your connection and try again." });
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = undefined;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      throw new ApiError(res.status, { title: `The service returned HTTP ${res.status}` });
    }
  }
  if (!res.ok) throw new ApiError(res.status, (data as Record<string, unknown>) ?? {});
  return data as T;
}

export function qs(params: Record<string, string | number | boolean | null | undefined | string[]>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "" || v === false) continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, x));
    else sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}
