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
