import { expect, test, type Page } from "@playwright/test";

import { dobForAge, expectAccessible, newVerifiedUser, uniqueEmail } from "../lib/helpers";

/*
 * Service worker spike (risk R7, docs/PWA_OFFLINE_STRATEGY.md): Serwist built under Turbopack installs, serves the
 * offline page for documents opened without a connection, and never puts API responses or pages in Cache Storage.
 */

async function controlledByServiceWorker(page: Page): Promise<void> {
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  // The worker does not claim open pages (updates must wait, see sw.ts), so it controls the next load.
  await page.reload();
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);
}

test.beforeEach(() => {
  test.skip(test.info().project.name !== "w1280", "the service worker behaves the same at every width");
});

test("a page opened offline shows the offline page from the service worker", async ({ page, context }) => {
  await page.goto("/");
  await controlledByServiceWorker(page);

  await context.setOffline(true);
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { level: 1, name: "You are offline" })).toBeVisible();
  await expectAccessible(page);
  await context.setOffline(false);

  await page.goto("/privacy");
  await expect(page.getByRole("heading", { level: 1, name: "Privacy notice" })).toBeVisible();
});

test("signed-in browsing stores no API responses or pages in Cache Storage", async ({ page }) => {
  await page.goto("/");
  await controlledByServiceWorker(page);
  await newVerifiedUser(page, { name: "Cache Check", email: uniqueEmail("pwa"), dob: dobForAge(23) });
  await page.goto("/dashboard/privacy");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  const cached = await page.evaluate(async () => {
    const urls: string[] = [];
    for (const name of await caches.keys()) {
      const cache = await caches.open(name);
      for (const request of await cache.keys()) urls.push(new URL(request.url).pathname);
    }
    return urls;
  });
  expect(cached.length).toBeGreaterThan(0);
  const unexpected = cached.filter((path) => !path.startsWith("/_next/static/") && path !== "/offline");
  expect(unexpected).toEqual([]);
});
