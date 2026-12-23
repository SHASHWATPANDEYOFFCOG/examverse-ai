import { ExamView } from "./exam-view";

export default async function Page({ params }: PageProps<"/exams/[slug]">) {
  const { slug } = await params;
  return <ExamView slug={slug} />;
}
