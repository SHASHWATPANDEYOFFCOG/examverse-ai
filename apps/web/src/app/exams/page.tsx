import type { Metadata } from "next";
import { Suspense } from "react";
import { ExamExplorer } from "./explorer";

export const metadata: Metadata = { title: "Exam explorer" };

export default function Page() {
  return (
    <Suspense>
      <ExamExplorer />
    </Suspense>
  );
}
