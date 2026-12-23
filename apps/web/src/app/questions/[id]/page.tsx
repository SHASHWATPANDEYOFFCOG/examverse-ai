import { QuestionPage } from "./question-page";

export default async function Page({ params }: PageProps<"/questions/[id]">) {
  const { id } = await params;
  return <QuestionPage id={id} />;
}
