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
  await expect(guardian.getByRole("heading", { name: "Meera" })).toBeVisible();
  await expectAccessible(guardian);

  await minor.reload();
  await expect(minor.getByText("Your account is active with your guardian's consent.")).toBeVisible();

  await minorCtx.close();
  await guardianCtx.close();
});
