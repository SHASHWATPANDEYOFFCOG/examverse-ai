const SENTINEL = "https://sentinel.invalid";

/**
 * Returns a same-origin path to redirect to after sign-in, or `fallback`.
 * Parsing with the URL API (not string prefixes) catches tricks that browsers normalise into another origin:
 * protocol-relative "//host", backslashes, and tab/newline characters that URL parsing strips.
 */
export function safeNext(value: string | null | undefined, fallback = "/dashboard"): string {
  if (!value || !value.startsWith("/")) return fallback;
  let url: URL;
  try {
    url = new URL(value, SENTINEL);
  } catch {
    return fallback;
  }
  if (url.origin !== SENTINEL) return fallback;
  return `${url.pathname}${url.search}${url.hash}`;
}
