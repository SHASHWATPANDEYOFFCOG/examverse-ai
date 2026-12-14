import type { NextConfig } from "next";

// The browser only ever talks to this origin; /api/v1 is proxied to the API so session cookies stay first-party
// (`__Host-` prefix, SameSite) and CORS is never needed. API_ORIGIN is server-side configuration, not a secret.
const API_ORIGIN = process.env.EXAMVERSE_API_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  transpilePackages: ["@examverse/ui", "@examverse/api-client"],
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

export default nextConfig;
