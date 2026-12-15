import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { LoadError } from "@/components/content-states";
import { PageContainer } from "@/components/layout";
import { Practice } from "@/components/question/practice";
import { type PublicQuestion, QuestionView } from "@/components/question/question-view";
import { titled } from "@/lib/page-title";
import { parseSpec } from "@/lib/question-spec";
import { param, publicGet, query } from "@/lib/server-api";

type Params = { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { id } = await params;
  if (!UUID.test(id)) return { title: titled("Question") };
  const res = await publicGet<PublicQuestion>(`/api/v1/questions/${id}`);
  if (!res.ok) return { title: titled("Question") };
  const q = res.data;
  return {
    title: titled(
      `${q.paper ? `${q.paper.year} ${q.paper.paper_code} ` : ""}Question${q.question_number ? ` ${q.question_number}` : ""}`,
    ),
  };
}

export default async function QuestionPage({ params, searchParams }: Params) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const res = await publicGet<PublicQuestion>(`/api/v1/questions/${id}`);
  if (!res.ok && res.status === 404) notFound();
  if (!res.ok)
    return (
      <PageContainer lang="en">
        <LoadError status={res.status} requestId={res.requestId} what="This question" retryHref={`/questions/${id}`} />
      </PageContainer>
    );
  const q = res.data;
  const hasHindi = q.original_language === "hi" || q.translations.some((t) => t.language === "hi");
  const language = param((await searchParams).lang, 2) === "hi" && hasHindi ? "hi" : "en";
  const spec = parseSpec(q.answer_spec);
  return (
    <PageContainer lang="en">
      <nav aria-label="Breadcrumb" className="mb-4 text-sm">
        <Link href="/exams" className="text-primary underline underline-offset-4">
          Exams
        </Link>{" "}
        /{" "}
        <Link href={`/exams/${q.exam_slug}`} className="text-primary underline underline-offset-4">
          {q.exam_slug}
        </Link>{" "}
        /{" "}
        <Link href={`/questions${query({ exam: q.exam_slug })}`} className="text-primary underline underline-offset-4">
          Questions
        </Link>
      </nav>
      <h1 className="sr-only">Question {q.question_number ?? ""}</h1>
      {hasHindi ? (
        <nav aria-label="Question language" className="mb-3 flex gap-4 text-sm">
          {(["en", "hi"] as const).map((l) => (
            <Link
              key={l}
              href={`/questions/${id}${l === "hi" ? "?lang=hi" : ""}`}
              aria-current={language === l ? "true" : undefined}
              lang={l}
              className={`inline-flex min-h-11 items-center border-b-2 ${language === l ? "border-accent" : "border-transparent text-primary underline underline-offset-4"}`}
            >
              {l === "hi" ? "हिंदी" : "English"}
            </Link>
          ))}
        </nav>
      ) : null}
      <div className="flex flex-col gap-6">
        <QuestionView question={q} language={language} />
        {spec ? <Practice questionId={q.id} spec={spec} /> : null}
      </div>
    </PageContainer>
  );
}
