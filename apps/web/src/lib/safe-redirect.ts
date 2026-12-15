const SENTINEL = "https://sentinel.invalid";

/**
 * Returns a same-origin path to redirect to after sign-in, or `fallback`.
 * Parsing with the URL API (not string prefixes) catches tricks that browsers normalise into another origin:
 * protocol-relative "//host", backslashes, and tab/newline characters that URL parsing strips.
 * The result is checked again as it will be used: dot segments ("/.//host", "/%2e//host") normalise to a path that
 * starts with "//", which is same-origin while parsed against a base but another origin once handed to the router.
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
  const path = `${url.pathname}${url.search}${url.hash}`;
  if (!path.startsWith("/") || path.startsWith("//") || path.startsWith("/\\")) return fallback;
  if (new URL(path, SENTINEL).origin !== SENTINEL) return fallback;
  return path;
}
