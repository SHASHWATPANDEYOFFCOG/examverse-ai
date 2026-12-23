"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./logo";

export function SiteFooter() {
  const path = usePathname();
  if (/^\/attempts\/[^/]+$/.test(path)) return null;
  return (
    <footer className="mt-16 bg-primary-deep text-white/80">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 sm:grid-cols-2 sm:px-6 lg:grid-cols-4">
        <div className="space-y-3 lg:col-span-2">
          <div className="flex items-center gap-2.5 text-white">
            <Logo className="size-7 rounded ring-1 ring-white/20" />
            <span className="font-serif text-lg font-semibold">ExamVerse AI</span>
          </div>
          <p className="max-w-md text-sm leading-relaxed">
            Previous-year questions are published only with verified rights. Repetition links and chapter tags are
            confirmed by human reviewers, and every analytic states how complete its data is.
          </p>
          <p className="text-xs text-white/60">
            ExamVerse AI is independent and is not affiliated with, endorsed by or connected to any examination body.
          </p>
        </div>
        <div>
          <h2 className="mb-3 text-sm font-semibold text-white">Platform</h2>
          <ul className="space-y-2 text-sm">
            <li><Link className="hover:text-white" href="/exams">Exam explorer</Link></li>
            <li><Link className="hover:text-white" href="/exams/gate-cse/questions">Question bank</Link></li>
            <li><Link className="hover:text-white" href="/mocks">Mock tests</Link></li>
            <li><Link className="hover:text-white" href="/uploads">Analyse your own paper</Link></li>
          </ul>
        </div>
        <div>
          <h2 className="mb-3 text-sm font-semibold text-white">Policies</h2>
          <ul className="space-y-2 text-sm">
            <li><Link className="hover:text-white" href="/privacy">Privacy notice</Link></li>
            <li><Link className="hover:text-white" href="/terms">Terms of use</Link></li>
            <li><Link className="hover:text-white" href="/copyright">Copyright &amp; takedown</Link></li>
            <li><Link className="hover:text-white" href="/privacy#grievance">Grievance officer</Link></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-white/10">
        <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-2 px-4 py-4 text-xs text-white/60 sm:px-6">
          <span>© {new Date().getFullYear()} ExamVerse AI · MIT licensed</span>
          <span>Demo content is original practice material, clearly labelled.</span>
        </div>
      </div>
    </footer>
  );
}
