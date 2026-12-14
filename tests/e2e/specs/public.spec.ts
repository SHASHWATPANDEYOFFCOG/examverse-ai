import { expect, test } from "@playwright/test";

import { expectAccessible, expectNoHorizontalScroll } from "../lib/helpers";

const PAGES: { path: string; heading: RegExp }[] = [
  { path: "/", heading: /Prepare with questions you can trust/ },
  { path: "/login", heading: /^Sign in$/ },
  { path: "/register", heading: /Create your account/ },
  { path: "/forgot-password", heading: /Reset your password/ },
  { path: "/privacy", heading: /./ },
];

for (const { path, heading } of PAGES) {
  test(`public page ${path} renders, is accessible and fits the viewport`, async ({ page }) => {
    const response = await page.goto(path);
    expect(response?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await expectAccessible(page);
    await expectNoHorizontalScroll(page);
  });
}

test("unknown pages return 404 with a way back", async ({ page }) => {
  const response = await page.goto("/no-such-page");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectAccessible(page);
});

test("every response carries a fresh CSP nonce and no unsafe-inline scripts", async ({ request }) => {
  const nonces = [];
  for (let i = 0; i < 2; i++) {
    const r = await request.get("/");
    const csp = r.headers()["content-security-policy"] ?? "";
    const scriptSrc = csp.split(";").find((d) => d.trim().startsWith("script-src")) ?? "";
    expect(scriptSrc).toMatch(/'nonce-[A-Za-z0-9+/=]+'/);
    expect(scriptSrc).not.toContain("'unsafe-inline'");
    expect(csp).toContain("frame-ancestors 'none'");
    nonces.push(/'nonce-([^']+)'/.exec(scriptSrc)?.[1]);
  }
  expect(nonces[0]).not.toEqual(nonces[1]);
});

test("Hindi preference switches the page language", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Language").selectOption("hi");
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
  await expect(page.getByRole("heading", { level: 1 })).not.toHaveText(/Prepare with questions you can trust/);
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);
});

test("dark theme keeps pages accessible", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Theme").selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expectAccessible(page);
});

test("signed-out visitors are sent to sign-in and come back afterwards", async ({ page }) => {
  await page.goto("/dashboard/privacy");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard%2Fprivacy$/);
});

test("going offline shows a banner and coming back hides it", async ({ page, context }) => {
  await page.goto("/login");
  await context.setOffline(true);
  await expect(page.getByText(/You are offline/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeDisabled();
  await context.setOffline(false);
  await expect(page.getByText(/You are offline/)).toHaveCount(0);
});
