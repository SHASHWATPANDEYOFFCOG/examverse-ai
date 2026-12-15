import { expect, test } from "@playwright/test";

import {
  dobForAge,
  expectAccessible,
  expectNoHorizontalScroll,
  mailLink,
  newVerifiedUser,
  uniqueEmail,
} from "../lib/helpers";

test("an under-18 student is blocked until a verified guardian consents", async ({ browser }) => {
  const minorEmail = uniqueEmail("minor");
  const guardianEmail = uniqueEmail("guardian");

  const minorCtx = await browser.newContext();
  const minor = await minorCtx.newPage();
  await newVerifiedUser(minor, { name: "Meera", email: minorEmail, dob: dobForAge(15) });
  await expect(minor.getByText("Because you are under 18")).toBeVisible();
  await minor.getByLabel("Parent or guardian's email address").fill(guardianEmail);
  await minor.getByLabel("Relationship").selectOption("PARENT");
  await minor.getByRole("button", { name: "Send request" }).click();
  await expect(minor.getByText("Request sent.")).toBeVisible();
  await expectAccessible(minor);

  const guardianCtx = await browser.newContext();
  const guardian = await guardianCtx.newPage();
  await newVerifiedUser(guardian, { name: "Sunita", email: guardianEmail, dob: dobForAge(45), type: "GUARDIAN" });
  await guardian.goto(await mailLink(guardian.request, guardianEmail, "guardian_invite"));
  await expect(guardian.getByRole("heading", { level: 1, name: "Consent request" })).toBeVisible();
  await expect(guardian.getByText("initial")).toContainText("M");
  // Decision is impossible before verification.
  await expect(guardian.getByRole("button", { name: /consent/ })).toBeDisabled();
  await expect(guardian.getByText("This environment uses a test check")).toBeVisible();
  await guardian.getByRole("button", { name: "Verify" }).click();
  await expect(guardian.getByText("Verification complete.")).toBeVisible();
  await guardian.getByLabel("Account").check();
  await guardian.getByLabel("Learning analytics").check();
  await expectAccessible(guardian);
  await expectNoHorizontalScroll(guardian);
  await guardian.getByRole("button", { name: "Give consent" }).click();
  await expect(guardian.getByText("Consent recorded.")).toBeVisible();

  await guardian.goto("/guardian");
  await expect(guardian).toHaveTitle("Guardian · ExamVerse");
  await expect(guardian.getByRole("heading", { name: "Meera" })).toBeVisible();
  await expect(guardian.getByText("Consent given", { exact: true })).toBeVisible();
  await expectAccessible(guardian);
  await expectNoHorizontalScroll(guardian);

  await minor.reload();
  await expect(minor.getByText("Your account is active with your guardian's consent.")).toBeVisible();

  // Withdrawing is confirmed first; cancelling changes nothing.
  const analytics = guardian.getByRole("listitem").filter({ hasText: "Learning analytics" });
  const withdraw = guardian.getByRole("button", { name: "Withdraw Learning analytics consent for Meera" });
  await withdraw.click();
  const dialog = guardian.getByRole("alertdialog");
  await expect(dialog.getByRole("heading", { name: "Withdraw learning analytics consent for Meera?" })).toBeVisible();
  await expectAccessible(guardian);
  await expectNoHorizontalScroll(guardian);
  await dialog.getByRole("button", { name: "Keep consent" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(withdraw).toBeFocused();
  await expect(analytics).toContainText("✓ given");
  await withdraw.click();
  await dialog.getByRole("button", { name: "Withdraw consent" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(analytics).toContainText("✕ not given");
  // Analytics is optional, so the child's account stays usable.
  await minor.reload();
  await expect(minor.getByText("Your account is active with your guardian's consent.")).toBeVisible();

  await minorCtx.close();
  await guardianCtx.close();
});

test("a guardian who refuses leaves the child's account blocked", async ({ browser }) => {
  const minorEmail = uniqueEmail("minor-refused");
  const guardianEmail = uniqueEmail("guardian-refuses");

  const minorCtx = await browser.newContext();
  const minor = await minorCtx.newPage();
  await newVerifiedUser(minor, { name: "Kabir", email: minorEmail, dob: dobForAge(14) });
  await minor.getByLabel("Parent or guardian's email address").fill(guardianEmail);
  await minor.getByRole("button", { name: "Send request" }).click();
  await expect(minor.getByText("Request sent.")).toBeVisible();

  const guardianCtx = await browser.newContext();
  const guardian = await guardianCtx.newPage();
  await newVerifiedUser(guardian, { name: "Farah", email: guardianEmail, dob: dobForAge(40), type: "GUARDIAN" });
  await guardian.goto(await mailLink(guardian.request, guardianEmail, "guardian_invite"));
  await guardian.getByRole("button", { name: "Verify" }).click();
  await expect(guardian.getByText("Verification complete.")).toBeVisible();
  await expect(guardian.getByText("Without account consent your child cannot use ExamVerse.")).toBeVisible();
  await guardian.getByRole("button", { name: "Refuse consent" }).click();
  await expect(guardian.getByText("Your decision is recorded. Your child's account stays blocked.")).toBeVisible();

  await minor.reload();
  await expect(minor.getByText("Because you are under 18")).toBeVisible();
  await expect(minor.getByText("Your account is active with your guardian's consent.")).toHaveCount(0);

  await minorCtx.close();
  await guardianCtx.close();
});
