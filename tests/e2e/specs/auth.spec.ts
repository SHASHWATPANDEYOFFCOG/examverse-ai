import { expect, test } from "@playwright/test";

import {
  dobForAge,
  expectAccessible,
  expectNoHorizontalScroll,
  newVerifiedUser,
  openMenuIfCollapsed,
  PASSWORD,
  registerViaUi,
  signInViaUi,
  uniqueEmail,
  verifyEmailViaUi,
} from "../lib/helpers";

test("adult registers, verifies, signs in, reviews privacy and signs out", async ({ page }) => {
  const email = uniqueEmail("adult");
  await newVerifiedUser(page, { name: "Asha", email, dob: dobForAge(24) });

  await expect(page.getByRole("heading", { level: 1, name: "Your dashboard" })).toBeVisible();
  await expect(page.getByText("Signed in as Asha")).toBeVisible();
  await expect(page.getByText("Your account is active.")).toBeVisible();
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);

  await page.getByRole("link", { name: "Privacy and data" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Privacy and data" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Consent history" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Where you are signed in" })).toBeVisible();
  await expect(page.getByText("Tick box when registering").first()).toBeVisible();
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);

  // Deleting the account is asked for twice; Escape backs out and returns focus to the button.
  await page.getByLabel("What do you need?").selectOption("ERASURE");
  const send = page.getByRole("button", { name: "Send request" });
  await send.click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog.getByRole("heading", { name: "Ask us to delete your account and data?" })).toBeVisible();
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(send).toBeFocused();
  await expect(page.getByText("You have not made any requests")).toBeVisible();
  await send.click();
  await dialog.getByRole("button", { name: "Send deletion request" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("Request received.")).toBeVisible();
  await expect(page.getByText("Delete my account and data").last()).toBeVisible();

  await page.goto("/dashboard/security");
  await expect(page.getByRole("heading", { level: 1, name: "Sign-in security" })).toBeVisible();
  await expect(page).toHaveTitle("Sign-in security · ExamVerse");
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);

  await openMenuIfCollapsed(page);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard$/);
});

test("sign-in refuses an off-site next parameter", async ({ page }) => {
  const email = uniqueEmail("redirect");
  await registerViaUi(page, { name: "Ravi", email, dob: dobForAge(30) });
  await verifyEmailViaUi(page, email);
  await signInViaUi(page, email, PASSWORD, "/\t/evil.example/steal");
  await expect(page).toHaveURL(/^http:\/\/localhost:3000\/dashboard$/);
});

test("a wrong password shows an announced error and stays on the page", async ({ page }) => {
  await signInViaUi(page, uniqueEmail("nobody"), "definitely the wrong passphrase");
  await expect(page.getByRole("alert").filter({ hasText: /./ }).first()).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
  await expectAccessible(page);
});

test("registration validates fields and links errors to inputs", async ({ page }) => {
  await page.goto("/register");
  await page.getByRole("button", { name: "Create account" }).click();
  const email = page.getByLabel("Email address");
  await expect(email).toHaveAttribute("aria-invalid", "true");
  await expect(email).toHaveAccessibleDescription(/./);
  await expectAccessible(page);
});

test("adults must accept the privacy notice; under-18s are not asked to", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Date of birth").fill(dobForAge(30));
  await expect(page.getByLabel(/I have read the privacy notice/)).toBeVisible();
  await page.getByLabel("Date of birth").fill(dobForAge(15));
  await expect(page.getByLabel(/I have read the privacy notice/)).toHaveCount(0);
});

test("an unticked privacy notice is reported on the box and focuses it", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Name to show").fill("Nisha");
  await page.getByLabel("Email address").fill(uniqueEmail("noconsent"));
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Date of birth").fill(dobForAge(30));
  await page.getByRole("button", { name: "Create account" }).click();
  const box = page.getByLabel(/I have read the privacy notice/);
  await expect(box).toHaveAttribute("aria-invalid", "true");
  await expect(box).toHaveAccessibleDescription(/Accept the privacy notice to create an account\./);
  await expect(box).toBeFocused();
  await expectAccessible(page);
});

test("a date of birth typed before the page finishes loading still shows the consent box", async ({ page }) => {
  // Hold back the JavaScript so the user types into server-rendered HTML before React hydrates.
  let release!: () => void;
  const gate = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/_next/static/chunks/**", async (route) => {
    await gate;
    await route.continue();
  });
  // Blocked scripts also hold back DOMContentLoaded, so wait only for the server-rendered field itself.
  await page.goto("/register", { waitUntil: "commit" });
  const dob = page.getByLabel("Date of birth");
  await dob.waitFor();
  await dob.fill(dobForAge(30));
  release();
  await expect(page.getByLabel(/I have read the privacy notice/)).toBeVisible();
});

test("credentials typed before the page finishes loading are used when signing in", async ({ page, browser }) => {
  const email = uniqueEmail("early");
  const setup = await browser.newContext();
  const setupPage = await setup.newPage();
  await registerViaUi(setupPage, { name: "Early Typist", email, dob: dobForAge(27) });
  await verifyEmailViaUi(setupPage, email);
  await setup.close();

  let release!: () => void;
  const gate = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/_next/static/chunks/**", async (route) => {
    await gate;
    await route.continue();
  });
  await page.goto("/login", { waitUntil: "commit" });
  const emailField = page.getByLabel("Email address");
  await emailField.waitFor();
  await emailField.fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  release();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
});
