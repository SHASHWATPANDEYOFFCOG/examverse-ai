import type { Metadata } from "next";
import { Attempt } from "./attempt";

export const metadata: Metadata = { title: "Mock test in progress" };

export default async function Page({ params }: PageProps<"/attempts/[id]">) {
  const { id } = await params;
  return <Attempt id={id} />;
}
