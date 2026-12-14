import AxeBuilder from "@axe-core/playwright";
import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const PASSWORD = "a long and memorable e2e passphrase";

/** ISO date of birth for someone who is `years` old today (with a margin of a few days). */
export function dobForAge(years: number): string {
  const d = new Date();
  d.setFullYear(d.getFullYear() - years);
  d.setDate(d.getDate() - 7);
  return d.toISOString().slice(0, 10);
}

function isAdultDob(dob: string): boolean {
  return dob <= dobForAge(18);
}

export function uniqueEmail(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}@example.test`;
}

/** Latest link of `template` sent to `to`, read from the development mailbox (not mounted in staging/production). */
export async function mailLink(request: APIRequestContext, to: string, template: string): Promise<string> {
  let link: string | undefined;
  await expect
    .poll(
      async () => {
        const r = await request.get(`/api/v1/dev/mailbox?to=${encodeURIComponent(to)}`);
        const body = (await r.json()) as { data: { template_key: string; payload: { link?: string } }[] };
        link = body.data.find((m) => m.template_key === template)?.payload.link;
        return link;
      },
      { message: `${template} email to ${to}` },
    )
    .toBeTruthy();
  return link!;
}

/** WCAG 2.2 A/AA rules; serious and critical findings fail the test (DEFINITION OF DONE). */
export async function expectAccessible(page: Page): Promise<void> {
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  const serious = result.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} -> ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
  expect(serious, `axe on ${page.url()}`).toEqual([]);
}

export async function expectNoHorizontalScroll(page: Page): Promise<void> {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, `horizontal overflow on ${page.url()}`).toBeLessThanOrEqual(0);
}

export interface NewAccount {
  name: string;
  email: string;
  dob: string;
  type?: "STUDENT" | "GUARDIAN";
}

export async function registerViaUi(page: Page, a: NewAccount, { adultConsent = true } = {}): Promise<void> {
  await page.goto("/register");
  await page.getByLabel("Name to show").fill(a.name);
  await page.getByLabel("Email address").fill(a.email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Date of birth").fill(a.dob);
  if (a.type) await page.getByLabel("Account type").selectOption(a.type);
  if (adultConsent) await page.getByLabel(/I have read the privacy notice/).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Check your email", level: 1 })).toBeVisible();
}

export async function verifyEmailViaUi(page: Page, email: string): Promise<void> {
  await page.goto(await mailLink(page.request, email, "verify_email"));
  await expect(page.getByText("Your email address is verified")).toBeVisible();
}

export async function signInViaUi(page: Page, email: string, password = PASSWORD, next?: string): Promise<void> {
  await page.goto(next ? `/login?next=${encodeURIComponent(next)}` : "/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export async function newVerifiedUser(page: Page, a: NewAccount): Promise<void> {
  await registerViaUi(page, a, { adultConsent: isAdultDob(a.dob) });
  await verifyEmailViaUi(page, a.email);
  await signInViaUi(page, a.email);
  await expect(page).toHaveURL(/\/dashboard$/);
}

/** Opens the mobile menu when the desktop navigation is hidden. */
export async function openMenuIfCollapsed(page: Page): Promise<void> {
  const toggle = page.getByRole("button", { name: "Menu" });
  if (await toggle.isVisible()) {
    if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
  }
}
