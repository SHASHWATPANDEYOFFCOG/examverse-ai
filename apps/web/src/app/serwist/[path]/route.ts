import { createSerwistRoute } from "@serwist/turbopack";

// Built once at `next build` (force-static). The revision versions the precached offline page per build.
const revision = process.env.EXAMVERSE_BUILD_REVISION || crypto.randomUUID();

export const { dynamic, dynamicParams, revalidate, generateStaticParams, GET } = createSerwistRoute({
  swSrc: "src/sw/sw.ts",
  // Hashed build output only; public/ holds nothing to precache.
  globPatterns: [".next/static/**/*.{js,css,woff2}"],
  additionalPrecacheEntries: [{ url: "/offline", revision }],
  // No public source map for the worker.
  esbuildOptions: { sourcemap: false },
  useNativeEsbuild: true,
});
