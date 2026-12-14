"use client";

import { useEffect } from "react";

/** Registers the service worker in production builds (docs/PWA_OFFLINE_STRATEGY.md). Failure is not fatal. */
export function ServiceWorkerRegistration() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/serwist/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => {
      // The site works without it; offline fallback is simply unavailable.
    });
  }, []);
  return null;
}
