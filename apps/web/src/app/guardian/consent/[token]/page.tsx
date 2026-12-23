import { Consent } from "./consent";

export default async function Page({ params }: PageProps<"/guardian/consent/[token]">) {
  const { token } = await params;
  return <Consent token={token} />;
}
