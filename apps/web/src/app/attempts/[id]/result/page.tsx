import type { Metadata } from "next";
import { Result } from "./result";

export const metadata: Metadata = { title: "Mock result" };

export default async function Page({ params }: PageProps<"/attempts/[id]/result">) {
  const { id } = await params;
  return <Result id={id} />;
}
