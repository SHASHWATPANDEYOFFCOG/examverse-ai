import type { Metadata } from "next";
import Link from "next/link";
import { Prose } from "@/components/prose";
import { Container, PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Terms of use" };

export default function Page() {
  return (
    <>
      <PageHeader title="Terms of use" description="The short version: practise honestly, upload only what you may use, and tell us if something is wrong." />
      <Container>
        <Prose>
          <h2>The service</h2>
          <p>
            ExamVerse AI is an independent preparation tool. It is not affiliated with any examination authority, and
            its mock tests and analytics do not predict any official result.
          </p>
          <h2>Content and rights</h2>
          <p>
            Public questions are published only from sources whose rights we have verified. Demo content is original
            practice material written for this platform and is labelled as such. If you believe something infringes
            your rights, use the <Link href="/copyright">copyright and takedown form</Link>.
          </p>
          <h2>Your uploads</h2>
          <ul>
            <li>Upload only documents you are entitled to use for personal study.</li>
            <li>Uploads stay private to your account and are never added to the public bank.</li>
            <li>Files are limited to 10 MB, PDF or plain text, and you can delete them at any time.</li>
          </ul>
          <h2>AI explanations</h2>
          <p>AI-generated explanations can be wrong. They are labelled, and reviewed solutions always take precedence.</p>
          <h2>Acceptable use</h2>
          <p>Do not scrape the service, share accounts, attempt to bypass rate limits, or interfere with other users.</p>
        </Prose>
      </Container>
    </>
  );
}
