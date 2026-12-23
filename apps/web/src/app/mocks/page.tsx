import type { Metadata } from "next";
import { Suspense } from "react";
import { Mocks } from "./mocks";

export const metadata: Metadata = { title: "Mock tests" };

export default function Page() {
  return (
    <Suspense>
      <Mocks />
    </Suspense>
  );
}
