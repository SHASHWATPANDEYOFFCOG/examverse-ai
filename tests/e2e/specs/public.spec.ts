import { expect, test } from "@playwright/test";

import { expectAccessible, expectNoHorizontalScroll } from "../lib/helpers";

const PAGES: { path: string; heading: RegExp }[] = [
  { path: "/", heading: /Prepare with questions you can trust/ },
  { path: "/login", heading: /^Sign in$/ },
  { path: "/register", heading: /Create your account/ },
  { path: "/forgot-password", heading: /Reset your password/ },
  { path: "/privacy", heading: /./ },
  { path: "/verify-email", heading: /Verify your email/ },
  { path: "/reset-password", heading: /Choose a new password/ },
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
  // The choice carries to the next page, including its document title.
  await page.goto("/register");
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
  await expect(page).not.toHaveTitle(/Create your account/);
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
  for (const path of ["/login", "/register", "/privacy"]) {
    await page.goto(path);
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expectAccessible(page);
  }
});

test("pages have their own document titles", async ({ page }) => {
  await page.goto("/login");
  await expect(page).toHaveTitle("Sign in · ExamVerse");
  await page.goto("/register");
  await expect(page).toHaveTitle("Create your account · ExamVerse");
});

/** WCAG relative luminance contrast of two CSS rgb() colours. */
function contrast(a: string, b: string): number {
  const lum = (c: string) => {
    const [r, g, bl] = (c.match(/[\d.]+/g) ?? []).slice(0, 3).map(Number).map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * bl!;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}

for (const theme of ["light", "dark"] as const) {
  test(`the keyboard focus ring in the header is visible (${theme})`, async ({ page }) => {
    await page.goto("/");
    if (theme === "dark") {
      await page.getByLabel("Theme").selectOption("dark");
      await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
      await page.reload();
    }
    // Tab through every control in the site header. The ring is drawn outside the control (outline-offset), so it is
    // measured against the background behind the control, not the control's own fill.
    let checked = 0;
    for (let i = 0; i < 12; i++) {
      await page.keyboard.press("Tab");
      const r = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null;
        if (!el?.closest("header")) return null;
        const style = getComputedStyle(el);
        let node: HTMLElement | null = el.parentElement;
        let bg = "rgba(0, 0, 0, 0)";
        while (node && /rgba\(.*,\s*0\)|transparent/.test(bg)) {
          bg = getComputedStyle(node).backgroundColor;
          node = node.parentElement;
        }
        return {
          name: el.textContent?.trim() || el.getAttribute("aria-label") || el.tagName,
          ring: style.outlineColor,
          style: style.outlineStyle,
          width: parseFloat(style.outlineWidth),
          background: bg,
        };
      });
      if (!r) break;
      checked++;
      expect(r.style, `${r.name} has a focus outline`).not.toBe("none");
      expect(r.width, `${r.name} outline width`).toBeGreaterThanOrEqual(2);
      // WCAG 2.4.11/1.4.11: the indicator needs at least 3:1 against what is next to it.
      expect(contrast(r.ring, r.background), `${r.name}: ring ${r.ring} on ${r.background}`).toBeGreaterThanOrEqual(3);
    }
    expect(checked, "header controls take keyboard focus").toBeGreaterThanOrEqual(3);
  });
}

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
