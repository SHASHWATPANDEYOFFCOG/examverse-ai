import type { Metadata } from "next";
import Link from "next/link";
import { Prose } from "@/components/prose";
import { Container, PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Privacy notice" };

export default function Page() {
  return (
    <>
      <PageHeader title="Privacy notice" description="Version 2026-12 · written to the Digital Personal Data Protection Act, 2023 and its Rules." />
      <Container>
        <Prose>
          <h2>What we collect and why</h2>
          <ul>
            <li><strong>Account:</strong> name, e-mail, date of birth and a password hash, to run your account and to apply the rules for users under 18.</li>
            <li><strong>Study records:</strong> answers, time spent, mock scores and bookmarks, to show your own analytics.</li>
            <li><strong>Your uploads:</strong> PDFs you choose to analyse. They are private to you, never published, and never used to train any model.</li>
            <li><strong>Security logs:</strong> sign-in sessions and an audit trail of administrative actions.</li>
          </ul>
          <p>We do not sell data, show advertising, or track behaviour across other sites.</p>

          <h2>Users under 18</h2>
          <p>
            Accounts for anyone under 18 stay locked until a parent or guardian approves them through a link we e-mail to
            them. We do not track, profile or target advertising at children.
          </p>

          <h2>AI processing</h2>
          <p>
            When a classification rule is unsure, or when you ask for an explanation, the question text (never your
            personal details) may be sent to the configured AI provider. AI output is labelled and is reviewed by a
            person before it affects anything published.
          </p>

          <h2>Your rights</h2>
          <ul>
            <li>Download everything we hold about you from <Link href="/account">Account &amp; privacy</Link>.</li>
            <li>Erase your account at any time. Personal fields are removed immediately and your uploads are deleted.</li>
            <li>Withdraw consent by erasing the account; processing stops at once.</li>
          </ul>

          <h2>Retention</h2>
          <p>
            Study records are kept while your account is active. Security audit records are retained as required by law,
            with personal fields removed on erasure.
          </p>

          <h2 id="grievance">Grievance officer</h2>
          <p>
            Questions or complaints about your data can be sent to the Grievance Officer at{" "}
            <a href="mailto:grievance@examverse.dev">grievance@examverse.dev</a>. We acknowledge within 24 hours and resolve within the period the
            Rules require. You may also approach the Data Protection Board of India.
          </p>
        </Prose>
      </Container>
    </>
  );
}
