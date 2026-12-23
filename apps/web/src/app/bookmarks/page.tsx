"use client";

import { Gate } from "@/components/gate";
import { BookmarkButton, Practice, QuestionMeta } from "@/components/question";
import { Card, Container, Empty, ErrorNotice, Loading, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { QuestionCard } from "@/lib/types";

export default function Page() {
  return (
    <Gate>
      <Bookmarks />
    </Gate>
  );
}

function Bookmarks() {
  const list = useApi<QuestionCard[]>("/me/bookmarks", { auth: true, staleTime: 0 });
  return (
    <>
      <PageHeader title="Bookmarks" description="Questions you saved to come back to." />
      <Container className="max-w-4xl space-y-4">
        {list.isLoading && <Loading rows={3} />}
        {list.error && <ErrorNotice error={list.error} />}
        {list.data?.length === 0 && <Empty title="Nothing saved yet">Use “Save” on any question in the bank to keep it here.</Empty>}
        {list.data?.map((q) => (
          <Card key={q.id} className="space-y-4 p-4 sm:p-6">
            <div className="flex items-start justify-between gap-3">
              <QuestionMeta q={q} />
              <BookmarkButton q={q} />
            </div>
            <Practice q={q} />
          </Card>
        ))}
      </Container>
    </>
  );
}
