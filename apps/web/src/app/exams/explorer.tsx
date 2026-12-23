"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Container, DemoBadge, Empty, ErrorNotice, inputClass, Loading, PageHeader } from "@/components/ui";
import { qs } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { ExamSummary } from "@/lib/types";

export function ExamExplorer() {
  const params = useSearchParams();
  const router = useRouter();
  const initial = params.get("q") ?? "";
  const [q, setQ] = useState(initial);
  const [debounced, setDebounced] = useState(initial);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(q.trim()), 250);
    return () => clearTimeout(id);
  }, [q]);
  useEffect(() => {
    router.replace(`/exams${qs({ q: debounced })}`, { scroll: false });
  }, [debounced, router]);

  const exams = useApi<ExamSummary[]>(`/exams${qs({ q: debounced })}`, { placeholderData: (p) => p });
  const categories = [...new Set((exams.data ?? []).map((e) => e.category))];

  return (
    <>
      <PageHeader
        title="Exam explorer"
        description="Syllabus, paper availability and analytics for each examination. Coverage is shown exactly as it stands."
      />
      <Container className="space-y-6">
        <div className="relative max-w-md">
          <label htmlFor="q" className="sr-only">
            Search exams
          </label>
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
          <input id="q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or category" className={`${inputClass} pl-9`} />
        </div>
        {exams.isLoading && <Loading />}
        {exams.error && <ErrorNotice error={exams.error} retry={() => exams.refetch()} />}
        {exams.data && exams.data.length === 0 && <Empty title="No exams match your search">Try a shorter name, such as “GATE”.</Empty>}
        {categories.map((cat) => (
          <section key={cat} aria-labelledby={`cat-${cat}`}>
            <h2 id={`cat-${cat}`} className="mb-3 text-sm font-semibold uppercase tracking-wider text-muted">
              {cat}
            </h2>
            <div className="overflow-hidden rounded-lg border border-line bg-content">
              {exams.data!
                .filter((e) => e.category === cat)
                .map((e, i) => (
                  <Link
                    key={e.id}
                    href={`/exams/${e.slug}`}
                    className={`grid gap-3 p-4 transition-colors hover:bg-primary-soft/40 sm:grid-cols-[1fr_auto] sm:items-center sm:p-5 ${i ? "border-t border-line" : ""}`}
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-lg font-semibold text-primary-deep">{e.name}</span>
                        {e.is_demo && <DemoBadge />}
                      </div>
                      <p className="mt-0.5 text-sm text-muted">{e.conducting_body}</p>
                      <p className="measure mt-1.5 text-sm">{e.description}</p>
                    </div>
                    <dl className="flex gap-6 text-sm sm:text-right">
                      <div>
                        <dt className="text-xs text-muted">Questions</dt>
                        <dd className="font-semibold tabular-nums">{e.published_questions}</dd>
                      </div>
                      <div>
                        <dt className="text-xs text-muted">Papers</dt>
                        <dd className="font-semibold tabular-nums">{e.papers}</dd>
                      </div>
                      <div>
                        <dt className="text-xs text-muted">Duration</dt>
                        <dd className="font-semibold tabular-nums">{e.duration_minutes} min</dd>
                      </div>
                    </dl>
                  </Link>
                ))}
            </div>
          </section>
        ))}
      </Container>
    </>
  );
}
