"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { BookmarkButton, Practice, QuestionMeta, SimilarList, SourceLine } from "@/components/question";
import { Card, Container, Empty, ErrorNotice, Loading, Section } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { QuestionDetail } from "@/lib/types";

export function QuestionPage({ id }: { id: string }) {
  const q = useApi<QuestionDetail>(`/questions/${id}`);
  if (q.isLoading) {
    return (
      <Container>
        <Loading rows={4} />
      </Container>
    );
  }
  if (q.error || !q.data) {
    return (
      <Container>
        <ErrorNotice error={q.error ?? new Error("Question not found")} />
      </Container>
    );
  }
  const d = q.data;
  return (
    <Container className="max-w-4xl space-y-8">
      <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1.5 text-sm text-muted">
        <Link href={`/exams/${d.exam_slug}`} className="hover:text-primary hover:underline">
          Exam
        </Link>
        <ChevronRight className="size-3.5" aria-hidden />
        <Link href={`/exams/${d.exam_slug}/questions`} className="hover:text-primary hover:underline">
          Question bank
        </Link>
        <ChevronRight className="size-3.5" aria-hidden />
        <span>{d.paper_title ?? "Question"}</span>
      </nav>
      <Card className="p-5 sm:p-8">
        <div className="mb-5 flex items-start justify-between gap-3">
          <QuestionMeta q={d} />
          <BookmarkButton q={d} />
        </div>
        <Practice q={d} />
        <div className="mt-6 border-t border-line pt-4">
          <SourceLine q={d} />
        </div>
      </Card>
      <Section
        title="Asked before, or asked like this"
        description="Links between papers confirmed by a reviewer: exact repeats, near repeats with changed numbers, and questions on the same concept."
      >
        {d.similar.length ? <SimilarList items={d.similar} /> : <Empty title="No confirmed links to other papers" />}
      </Section>
    </Container>
  );
}
