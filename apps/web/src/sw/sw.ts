/// <reference lib="esnext" />
/// <reference lib="webworker" />
/*
 * Service worker (docs/PWA_OFFLINE_STRATEGY.md §2). Built by esbuild at `next build` through the Serwist route
 * (src/app/serwist/[path]/route.ts) and served at /serwist/sw.js with scope "/".
 *
 * - Precache: hashed static assets and the offline page only.
 * - Never cached: API responses (personal or rights-controlled data), pages and RSC payloads (rendered per user,
 *   per-request CSP nonce). Tokens are HttpOnly cookies and never reach the worker's caches.
 * - Updates wait for every tab to close (no skipWaiting/clientsClaim): the "new version" prompt, which must never
 *   appear during a mock attempt, arrives with the offline work in M7.
 */
import type { PrecacheEntry, SerwistGlobalConfig } from "serwist";
import { NetworkOnly, Serwist } from "serwist";

declare global {
  interface WorkerGlobalScope extends SerwistGlobalConfig {
    __SW_MANIFEST: (PrecacheEntry | string)[] | undefined;
  }
}

declare const self: ServiceWorkerGlobalScope;

const serwist = new Serwist({
  precacheEntries: self.__SW_MANIFEST,
  skipWaiting: false,
  clientsClaim: false,
  navigationPreload: false,
  runtimeCaching: [
    { matcher: ({ url, sameOrigin }) => sameOrigin && url.pathname.startsWith("/api/"), handler: new NetworkOnly() },
    { matcher: ({ request }) => request.mode === "navigate", handler: new NetworkOnly() },
    { matcher: ({ request }) => request.headers.get("RSC") === "1", handler: new NetworkOnly() },
  ],
  fallbacks: {
    entries: [{ url: "/offline", matcher: ({ request }) => request.destination === "document" }],
  },
});

serwist.addEventListeners();
