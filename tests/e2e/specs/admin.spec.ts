import { expect, test } from "@playwright/test";

import { totp } from "../lib/totp";
import { dobForAge, expectAccessible, newVerifiedUser, signInViaUi, uniqueEmail } from "../lib/helpers";

const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL ?? "";
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "";

test("admin enrols two-step sign-in, then manages a user and checks the audit log", async ({ page, browser }) => {
  test.skip(test.info().project.name !== "w1280", "staff tools run once, at desktop width");
  test.skip(!ADMIN_EMAIL, "run through `pnpm e2e`, which seeds the admin account");

  // A student to act on.
  const studentEmail = uniqueEmail("target");
  const other = await browser.newContext();
  await newVerifiedUser(await other.newPage(), { name: "Target Student", email: studentEmail, dob: dobForAge(22) });
  await other.close();

  await signInViaUi(page, ADMIN_EMAIL, ADMIN_PASSWORD);
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByText("Two-step sign-in is required for your role.")).toBeVisible();

  // Admin tools stay closed until the session has a second factor.
  await page.goto("/admin");
  await expect(page.getByText("Two-step sign-in is required for admin tools.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Feature flags" })).toHaveCount(0);

  await page.getByRole("link", { name: "Set up two-step sign-in" }).click();
  await page.getByRole("button", { name: "Start setup" }).click();
  const secret = (await page.locator("code").first().innerText()).replace(/\s+/g, "");
  await page.getByLabel("Six-digit code from the app").fill(totp(secret));
  await page.getByRole("button", { name: "Turn on two-step sign-in" }).click();
  await expect(page.getByText("Two-step sign-in is on.").first()).toBeVisible();

  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Feature flags" })).toBeVisible();
  await expect(page.getByText("identity.minor_registration.enabled")).toBeVisible();
  await page.getByRole("button", { name: "Check audit log integrity" }).click();
  await expect(page.getByText(/Chain intact: \d+ entries checked\./)).toBeVisible();
  await expectAccessible(page);

  await page.goto("/admin/users");
  await page.getByLabel("Find by exact email address").fill(studentEmail);
  await page.getByRole("button", { name: "Search" }).click();
  const row = page.getByRole("listitem").filter({ hasText: studentEmail });
  await expect(row).toHaveCount(1);
  await row.getByLabel("Role").selectOption("QUESTION_REVIEWER");
  await row.getByRole("button", { name: "Grant" }).click();
  await expect(row.getByText(/Saved\./)).toBeVisible();
  await expect(row.getByText(/Roles: .*QUESTION_REVIEWER/)).toBeVisible();
  await row.getByLabel("Suspension reason").fill("E2E check of the suspend action");
  await row.getByRole("button", { name: "Suspend" }).click();
  await expect(row.getByText("suspended")).toBeVisible();
  await expectAccessible(page);

  // The admin cannot act on their own account.
  await page.getByLabel("Find by exact email address").fill(ADMIN_EMAIL);
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByText("You cannot change your own roles or suspend yourself.")).toBeVisible();

  await page.goto("/admin/audit");
  const table = page.getByRole("table");
  await expect(table).toBeVisible();
  await expect(table.getByRole("row")).not.toHaveCount(1);
  await expect(table.getByText(/role/i).first()).toBeVisible();
  await expectAccessible(page);
});
