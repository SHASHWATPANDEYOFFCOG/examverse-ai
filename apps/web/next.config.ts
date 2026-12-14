import { resolve } from "node:path";
import { withSerwist } from "@serwist/turbopack";
import type { NextConfig } from "next";

// The browser only ever talks to this origin; /api/v1 is proxied to the API so session cookies stay first-party
// (`__Host-` prefix, SameSite) and CORS is never needed. API_ORIGIN is server-side configuration, not a secret.
const API_ORIGIN = process.env.EXAMVERSE_API_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Container builds set NEXT_OUTPUT=standalone (apps/web/Dockerfile); local `next start` and E2E use the default.
  ...(process.env.NEXT_OUTPUT === "standalone"
    ? { output: "standalone" as const, outputFileTracingRoot: resolve(process.cwd(), "../..") }
    : {}),
  poweredByHeader: false,
  transpilePackages: ["@examverse/ui", "@examverse/api-client"],
  // No next/image optimisation: nothing needs it, it removes the /_next/image endpoint, and it lets us drop sharp
  // (libvips, LGPL-3.0) from the install (pnpm override in pnpm-workspace.yaml; DEPENDENCY_REGISTER §2).
  images: { unoptimized: true },
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${API_ORIGIN}/api/v1/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
        ],
      },
    ];
  },
};

// withSerwist keeps esbuild out of the server bundle; it builds the service worker in src/app/serwist/[path]/route.ts.
export default withSerwist(nextConfig);
