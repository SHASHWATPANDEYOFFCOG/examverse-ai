import { Suspense } from "react";
import { QuestionBank } from "./bank";

export default async function Page({ params }: PageProps<"/exams/[slug]/questions">) {
  const { slug } = await params;
  return (
    <Suspense>
      <QuestionBank slug={slug} />
    </Suspense>
  );
}
