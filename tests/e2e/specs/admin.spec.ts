import { expect, test } from "@playwright/test";

import { totp } from "../lib/totp";
import {
  dobForAge,
  expectAccessible,
  expectNoHorizontalScroll,
  newVerifiedUser,
  signInViaUi,
  uniqueEmail,
} from "../lib/helpers";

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
  // Binding an authenticator needs the password again.
  await expect(page.getByRole("button", { name: "Start setup" })).toBeDisabled();
  await page.getByLabel("Your password").fill(ADMIN_PASSWORD);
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
  await expect(page).toHaveTitle("Users · Admin · ExamVerse");
  await page.getByLabel("Find by exact email address").fill(studentEmail);
  await page.getByRole("button", { name: "Search" }).click();
  const row = page.getByRole("listitem").filter({ hasText: studentEmail });
  await expect(row).toHaveCount(1);
  await row.getByLabel("Role").selectOption("QUESTION_REVIEWER");
  await row.getByRole("button", { name: "Give role to Target Student" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("heading", { name: /Give Target Student the question reviewer role\?/ })).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Give role" })).toBeDisabled();
  await expectAccessible(page);
  // A wrong password is refused inside the dialog, and nothing changes.
  await dialog.getByLabel("Your password").fill("not the admin password at all");
  await dialog.getByRole("button", { name: "Give role" }).click();
  await expect(dialog.getByRole("alert").filter({ hasText: /./ }).first()).toBeVisible();
  await expect(row.getByText(/Roles: Student ·/)).toBeVisible();
  await dialog.getByLabel("Your password").fill(ADMIN_PASSWORD);
  await dialog.getByRole("button", { name: "Give role" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(row.getByText(/Saved\./)).toBeVisible();
  await expect(row.getByText(/Roles: .*Question reviewer/)).toBeVisible();

  // Escape cancels and puts focus back on the button that opened the dialog.
  const suspend = row.getByRole("button", { name: "Suspend Target Student" });
  await suspend.click();
  await expect(page.getByRole("alertdialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("alertdialog")).toHaveCount(0);
  await expect(suspend).toBeFocused();
  await expect(row.getByText("Suspended")).toHaveCount(0);

  await suspend.click();
  await dialog.getByLabel("Reason (kept in the audit log)").fill("E2E check of the suspend action");
  await dialog.getByLabel("Your password").fill(ADMIN_PASSWORD);
  await dialog.getByRole("button", { name: "Suspend account" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(row.getByText("Suspended")).toBeVisible();
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);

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
  await expectNoHorizontalScroll(page);
});

// Admin pages at the narrow widths, signed in as an admin whose two-step sign-in the stack set up in advance.
test("admin pages fit and stay accessible at narrow widths", async ({ page }) => {
  const width = test.info().project.name;
  test.skip(width === "w1280", "covered by the full admin flow above");
  const accounts = JSON.parse(process.env.E2E_WIDTH_ADMINS ?? "{}") as Record<
    string,
    { email: string; totp_secret: string }
  >;
  const account = accounts[width];
  test.skip(!account, "run through `pnpm e2e`, which seeds these accounts");

  await signInViaUi(page, account!.email, ADMIN_PASSWORD);
  // The stack used the current 30 s step to enrol, and a step is accepted once: sign in with the next one.
  await page
    .getByLabel("Six-digit code from your authenticator app")
    .fill(totp(account!.totp_secret, Date.now() + 30_000));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  await page.goto("/admin");
  await expect(page.getByRole("heading", { level: 1, name: "Admin overview" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Feature flags" })).toBeVisible();
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);

  await page.goto("/admin/users");
  await expect(page).toHaveTitle("Users · Admin · ExamVerse");
  await expect(page.getByText(/Roles: /).first()).toBeVisible();
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);
  // The confirmation dialog fits a phone screen too.
  await page
    .getByRole("button", { name: /^Suspend / })
    .first()
    .click();
  await expect(page.getByRole("alertdialog")).toBeVisible();
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("alertdialog")).toHaveCount(0);

  await page.goto("/admin/audit");
  await expect(page.getByRole("table")).toBeVisible();
  await expectAccessible(page);
  await expectNoHorizontalScroll(page);
});
