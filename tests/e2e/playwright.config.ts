import { defineConfig } from "@playwright/test";

// Run through `pnpm e2e` (scripts/e2e.mjs): it provides PostgreSQL, the API and a seeded admin.
const WEB = process.env.E2E_WEB_ORIGIN ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./specs",
  fullyParallel: true,
  // One local worker by default: the development machine has ~6 GB RAM and OneDrive syncing the repo (PROGRESS Q7).
  workers: process.env.E2E_WORKERS ? Number(process.env.E2E_WORKERS) : process.env.CI ? 2 : 1,
  retries: 0,
  forbidOnly: Boolean(process.env.CI),
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  outputDir: "test-results",
  use: {
    baseURL: WEB,
    browserName: "chromium",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    locale: "en-IN",
    timezoneId: "Asia/Kolkata",
  },
  // Spec Part I1 minimum widths. Admin flows run once, at desktop width (staff tools are desktop-first in M1).
  projects: [
    {
      name: "w360",
      use: { viewport: { width: 360, height: 780 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 },
    },
    { name: "w768", use: { viewport: { width: 768, height: 1024 }, hasTouch: true } },
    { name: "w1280", use: { viewport: { width: 1280, height: 800 } } },
  ],
  webServer: {
    command: "pnpm --filter @examverse/web start",
    url: WEB,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    stdout: "ignore",
    stderr: "pipe",
  },
});
