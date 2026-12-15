/*
 * Readable labels for API codes, so no page shows a raw enum such as QUESTION_REVIEWER. English only: the pages that
 * show these are English-only in M1 (staff tools by decision; the privacy and guardian pages until translated) and
 * render under lang="en". Unknown codes fall back to a readable form rather than failing.
 */

const ROLE: Record<string, string> = {
  STUDENT: "Student",
  GUARDIAN: "Guardian",
  QUESTION_REVIEWER: "Question reviewer",
  CONTENT_MANAGER: "Content manager",
  ADMIN: "Admin",
  SUPER_ADMIN: "Super admin",
};

const ACCOUNT_STATE: Record<string, string> = {
  PENDING_EMAIL: "Email not verified",
  PENDING_GUARDIAN_CONSENT: "Waiting for guardian consent",
  ACTIVE: "Active",
  ACTIVE_MINOR: "Active (guardian consent given)",
  RESTRICTED: "Restricted",
  SUSPENDED: "Suspended",
  PENDING_DELETION: "Deletion pending",
  DELETED: "Deleted",
};

const AGE_BAND: Record<string, string> = { ADULT: "18 or over", MINOR: "Under 18" };

const GUARDIAN_STATUS: Record<string, string> = {
  INVITED: "Invited",
  VERIFYING: "Verification not passed yet",
  VERIFIED: "Verified, decision pending",
  CONSENT_GIVEN: "Consent given",
  CONSENT_WITHDRAWN: "Consent withdrawn",
  REJECTED: "Consent refused",
  EXPIRED: "Invitation expired",
};

const PURPOSE: Record<string, string> = {
  ACCOUNT: "Account (required to use ExamVerse)",
  LEARNING_ANALYTICS: "Learning analytics",
  PRODUCT_ANALYTICS: "Product analytics",
  EMAIL_UPDATES: "Email updates",
  PRIVATE_UPLOAD_PROCESSING: "Processing your private uploads",
  AI_EXPLANATIONS: "AI explanations",
};

const CONSENT_METHOD: Record<string, string> = {
  CHECKBOX: "Tick box when registering",
  SETTINGS_PAGE: "In your privacy settings",
  GUARDIAN_FLOW: "By a parent or guardian",
  ADMIN_ON_REQUEST: "By staff, on your request",
};

const DSR_TYPE: Record<string, string> = {
  ACCESS: "Copy of my data",
  CORRECTION: "Correction",
  ERASURE: "Delete my account and data",
  CONSENT_WITHDRAWAL: "Withdraw consent",
  GRIEVANCE: "Grievance",
  NOMINATION: "Nomination",
};

const DSR_STATUS: Record<string, string> = {
  RECEIVED: "Received",
  VERIFYING: "Checking your identity",
  IN_PROGRESS: "In progress",
  COMPLETED: "Completed",
  REJECTED: "Declined",
};

function readable(code: string): string {
  const words = code.replaceAll("_", " ").toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const lookup = (table: Record<string, string>) => (code: string) => table[code] ?? readable(code);

export const roleLabel = lookup(ROLE);
export const accountStateLabel = lookup(ACCOUNT_STATE);
export const ageBandLabel = lookup(AGE_BAND);
export const guardianStatusLabel = lookup(GUARDIAN_STATUS);
export const purposeLabel = lookup(PURPOSE);
export const consentMethodLabel = lookup(CONSENT_METHOD);
export const requestTypeLabel = lookup(DSR_TYPE);
export const requestStatusLabel = lookup(DSR_STATUS);
