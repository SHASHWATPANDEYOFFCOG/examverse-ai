/*
 * Typed client for the ExamVerse API, generated from the API's OpenAPI document (`pnpm api-client:generate`).
 * Same-origin only: the web app proxies /api/v1 to the API, so cookies stay first-party and no token ever reaches
 * JavaScript. The CSRF token is read from the non-HttpOnly `__Host-ev_csrf` cookie and echoed in a header on writes.
 */
import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "./schema";

export type { components, paths } from "./schema";

export const CSRF_COOKIE = "__Host-ev_csrf";
const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export interface Problem {
  type: string;
  title: string;
  status: number;
  code: string;
  detail?: string;
  request_id?: string | null;
  errors?: { field: string; message: string }[];
}

export class ApiError extends Error {
  readonly problem: Problem;
  constructor(problem: Problem) {
    super(problem.detail ?? problem.title);
    this.name = "ApiError";
    this.problem = problem;
  }
  get status(): number {
    return this.problem.status;
  }
  get code(): string {
    return this.problem.code;
  }
}

export function readCookie(
  name: string,
  cookieString: string = typeof document === "undefined" ? "" : document.cookie,
) {
  for (const part of cookieString.split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return decodeURIComponent(v.join("="));
  }
  return undefined;
}

async function ensureCsrf(baseUrl: string): Promise<string | undefined> {
  let token = readCookie(CSRF_COOKIE);
  if (!token && typeof fetch !== "undefined") {
    await fetch(`${baseUrl}/api/v1/auth/csrf`, { credentials: "same-origin" });
    token = readCookie(CSRF_COOKIE);
  }
  return token;
}

export function createApiClient(baseUrl = "") {
  const client = createClient<paths>({ baseUrl, credentials: "same-origin" });
  const csrf: Middleware = {
    async onRequest({ request }) {
      if (UNSAFE.has(request.method)) {
        const token = await ensureCsrf(baseUrl);
        if (token) request.headers.set("X-CSRF-Token", token);
      }
      return request;
    },
  };
  client.use(csrf);
  return client;
}

/** Turn an openapi-fetch result into data or a thrown ApiError (problem+json). */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.response.ok) return result.data as T;
  const err = result.error as Partial<Problem> | undefined;
  throw new ApiError({
    type: err?.type ?? "/problems/http_error",
    title: err?.title ?? result.response.statusText,
    status: result.response.status,
    code: err?.code ?? "http_error",
    detail: err?.detail,
    request_id: err?.request_id ?? result.response.headers.get("x-request-id"),
    errors: err?.errors,
  });
}
