import type { Metadata } from "next";
import { Container, PageHeader } from "@/components/ui";
import { ComplaintForm } from "./complaint-form";

export const metadata: Metadata = { title: "Copyright & takedown" };

export default function Page() {
  return (
    <>
      <PageHeader
        title="Copyright and takedown"
        description="If you own rights in content shown here and did not permit its use, tell us. We acknowledge every notice and respond within 36 hours."
      />
      <Container className="grid gap-10 lg:grid-cols-[1fr_1.2fr]">
        <div className="measure space-y-3 text-[15px] text-muted">
          <h2 className="font-serif text-lg font-semibold text-primary-deep">How we handle notices</h2>
          <ol className="list-decimal space-y-2 pl-5">
            <li>Your notice is logged with a response deadline and assigned to an administrator.</li>
            <li>If the claim is upheld, the content is removed from the bank, from search and from future results.</li>
            <li>Mock results that included it keep your score but no longer show its text.</li>
            <li>We reply to the e-mail you provide with the outcome.</li>
          </ol>
          <p>Every published question records its source, licence and rights evidence, so we can check a claim quickly.</p>
        </div>
        <ComplaintForm />
      </Container>
    </>
  );
}
