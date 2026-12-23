"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { ChevronRight, Search, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { BookmarkButton, Practice, QuestionMeta, SourceLine } from "@/components/question";
import { Button, Card, Container, DemoBadge, Empty, ErrorNotice, inputClass, Loading, PageHeader } from "@/components/ui";
import { qs } from "@/lib/api";
import { qtypeLabel } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { ExamDetail, Page, QuestionCard } from "@/lib/types";

const selectClass = `${inputClass} h-10 py-0`;

export function QuestionBank({ slug }: { slug: string }) {
  const params = useSearchParams();
  const router = useRouter();
  const { api, status } = useSession();
  const exam = useApi<ExamDetail>(`/exams/${slug}`);
  const [showFilters, setShowFilters] = useState(false);

  const filters = {
    subject: params.get("subject") ?? "",
    chapter: params.get("chapter") ?? "",
    year: params.get("year") ?? "",
    qtype: params.get("qtype") ?? "",
    search: params.get("search") ?? "",
    sort: params.get("sort") ?? "recent",
  };
  const [search, setSearch] = useState(filters.search);

  const set = (patch: Partial<typeof filters>) => {
    const next = { ...filters, ...patch };
    if (patch.subject !== undefined) next.chapter = patch.chapter ?? "";
    router.replace(`/exams/${slug}/questions${qs({ ...next, sort: next.sort === "recent" ? "" : next.sort })}`, { scroll: false });
  };

  useEffect(() => {
    const id = setTimeout(() => {
      if (search.trim() !== filters.search) set({ search: search.trim() });
    }, 300);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const query = qs({ ...filters, sort: filters.sort, limit: 10 });
  const list = useInfiniteQuery({
    queryKey: ["bank", slug, query, status === "authenticated"],
    enabled: status !== "loading",
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      api<Page<QuestionCard>>(`/exams/${slug}/questions${query}${pageParam ? `&cursor=${pageParam}` : ""}`, { signal }),
    getNextPageParam: (last) => last.next_cursor,
  });

  const subjects = useMemo(() => exam.data?.subjects ?? [], [exam.data]);
  const chapters = useMemo(
    () => (filters.subject ? subjects.find((s) => s.id === filters.subject)?.chapters ?? [] : subjects.flatMap((s) => s.chapters)),
    [subjects, filters.subject],
  );
  const years = [...new Set((exam.data?.paper_list ?? []).map((p) => p.year))].sort((a, b) => b - a);
  const total = list.data?.pages[0]?.total;
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const active = [filters.subject, filters.chapter, filters.year, filters.qtype, filters.search].filter(Boolean).length;

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <Link href={`/exams/${slug}`} className="hover:text-primary hover:underline">
              {exam.data?.name ?? "Exam"}
            </Link>
            <ChevronRight className="size-3.5" aria-hidden />
            <span>Question bank</span>
            {exam.data?.is_demo && <DemoBadge />}
          </>
        }
        title="Previous-year question bank"
        description="Answer first, then check. Keys and solutions are revealed only after you attempt a question."
      />
      <Container className="grid gap-6 lg:grid-cols-[260px_1fr]">
        <aside className="lg:sticky lg:top-28 lg:self-start">
          <Button variant="secondary" className="mb-3 w-full lg:hidden" onClick={() => setShowFilters((s) => !s)} aria-expanded={showFilters}>
            <SlidersHorizontal className="size-4" aria-hidden /> Filters{active ? ` (${active})` : ""}
          </Button>
          <div className={`${showFilters ? "block" : "hidden"} space-y-4 rounded-lg border border-line bg-content p-4 lg:block`}>
            <div>
              <label htmlFor="search" className="mb-1.5 block text-sm font-medium">
                Search text
              </label>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
                <input id="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="e.g. deadlock" className={`${inputClass} pl-9`} />
              </div>
            </div>
            <FilterSelect id="subject" label="Subject" value={filters.subject} onChange={(v) => set({ subject: v })}>
              <option value="">All subjects</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </FilterSelect>
            <FilterSelect id="chapter" label="Chapter" value={filters.chapter} onChange={(v) => set({ chapter: v })}>
              <option value="">All chapters</option>
              {chapters.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </FilterSelect>
            <FilterSelect id="year" label="Year" value={filters.year} onChange={(v) => set({ year: v })}>
              <option value="">All years</option>
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </FilterSelect>
            <FilterSelect id="qtype" label="Question type" value={filters.qtype} onChange={(v) => set({ qtype: v })}>
              <option value="">All types</option>
              {Object.entries(qtypeLabel).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </FilterSelect>
            <FilterSelect id="sort" label="Order" value={filters.sort} onChange={(v) => set({ sort: v })}>
              <option value="recent">Newest papers first</option>
              <option value="oldest">Oldest papers first</option>
            </FilterSelect>
            {active > 0 && (
              <Button
                variant="ghost"
                size="sm"
                className="w-full"
                onClick={() => {
                  setSearch("");
                  router.replace(`/exams/${slug}/questions`, { scroll: false });
                }}
              >
                Clear filters
              </Button>
            )}
          </div>
        </aside>

        <div className="min-w-0 space-y-4">
          <p className="text-sm text-muted" aria-live="polite">
            {total === undefined ? "Loading questions…" : `${total} question${total === 1 ? "" : "s"}`}
          </p>
          {list.isLoading && <Loading rows={4} />}
          {list.error && <ErrorNotice error={list.error} retry={() => list.refetch()} />}
          {list.data && items.length === 0 && (
            <Empty title="No questions match these filters">Clear a filter or choose another chapter.</Empty>
          )}
          {items.map((q) => (
            <Card key={q.id} className="p-4 sm:p-6">
              <article aria-labelledby={`q-${q.id}`} className="space-y-4">
                <div className="flex items-start justify-between gap-3">
                  <QuestionMeta q={q} />
                  <div className="flex shrink-0 items-center gap-1">
                    <BookmarkButton q={q} />
                    <Link id={`q-${q.id}`} href={`/questions/${q.id}`} className="rounded-md px-2 py-1.5 text-sm font-medium text-primary hover:bg-primary-soft">
                      Open
                    </Link>
                  </div>
                </div>
                <Practice q={q} />
                <SourceLine q={q} />
              </article>
            </Card>
          ))}
          {list.hasNextPage && (
            <div className="flex justify-center">
              <Button variant="secondary" onClick={() => list.fetchNextPage()} busy={list.isFetchingNextPage}>
                Load more questions
              </Button>
            </div>
          )}
        </div>
      </Container>
    </>
  );
}

function FilterSelect({
  id,
  label,
  value,
  onChange,
  children,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium">
        {label}
      </label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)} className={selectClass}>
        {children}
      </select>
    </div>
  );
}
