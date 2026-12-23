import { DocumentView } from "./document-view";

export default async function Page({ params }: PageProps<"/uploads/[id]">) {
  const { id } = await params;
  return <DocumentView id={id} />;
}
