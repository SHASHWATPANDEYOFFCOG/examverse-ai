# ExamVerse AI — Performance budget

Status: Milestone 0 draft · 14 December 2026 · Spec Part I4
Targets only. **Nothing here has been measured.** Measurements are added to §6 with date, commit, device profile and
tool output when they exist.

## 1. Test profiles

| Profile | Definition |
| --- | --- |
| Lab mobile | Lighthouse 12+ mobile preset: Moto G Power-class CPU (4× slowdown), slow 4G (150 ms RTT, 1.6 Mbps down, 750 kbps up), 412×823 viewport |
| Lab desktop | Lighthouse desktop preset |
| Real low-end device | A ₹8,000–12,000 Android phone (model recorded in results) on a throttled network, before M8 |
| API environment | The load-test environment in `LOAD_TEST_PLAN.md` §2; numbers are only comparable within it |

## 2. Web vitals (p75, lab mobile; field RUM once live)

| Page | LCP | INP | CLS |
| --- | --- | --- | --- |
| `/` and `/exams/*` (public, server-rendered) | ≤ 2.0 s | ≤ 200 ms | ≤ 0.05 |
| `/dashboard/*` | ≤ 2.5 s | ≤ 200 ms | ≤ 0.1 |
| `/practice/*` | ≤ 2.5 s | ≤ 200 ms | ≤ 0.1 |
| `/mock/[mockId]` (attempt) | ≤ 2.5 s | ≤ 100 ms for answer select / next | ≤ 0.05 |
| `/admin/*` | ≤ 3.0 s (desktop profile) | ≤ 200 ms | ≤ 0.1 |

## 3. JavaScript budgets (gzipped, first load, measured from the Next.js build output)

| Route group | Budget | Notes |
| --- | --- | --- |
| Framework (Next root main files) | ≤ 135 KB | Measured 130.3 KB (Next 16.5.1, React 19.3.1), ADR-027 |
| Framework + app shell | ≤ 175 KB | Measured 172.2 KB; shell = TanStack Query, API client, UI primitives, strings |
| **Mock attempt page (total first load)** | **≤ 170 KB** | Own lean root layout (no TanStack Query, React Hook Form or Zod) + attempt UI + autosave queue + idb. KaTeX JS (size to be measured in M2) loaded only when the paper contains maths, and pre-rendered server-side to HTML+MathML where possible so the client does not need it for display. Recharts and Motion are **forbidden** on this route |
| Public content pages | ≤ 180 KB | Home, privacy notice, verify email, not found |
| Public pages with forms | ≤ 225 KB | Sign in, register, forgot/reset password (React Hook Form + Zod). Reduction planned (`zod/mini`, active-locale strings only) |
| Dashboard / guardian / analytics | ≤ 250 KB | Recharts lazy-loaded per chart |
| Admin | ≤ 350 KB | Desktop-first; still code-split per page |

M0 estimated 110 KB for framework + shell and 140 KB for public pages; the first measurement showed the framework
alone is 130 KB, so the budgets were re-baselined in ADR-027.

CSS: ≤ 35 KB gzipped per route. Fonts: Inter variable (Latin subset) + Noto Sans Devanagari subset, `font-display: swap`,
≤ 2 preloaded files, ≤ 120 KB total.

**Enforcement (M1):** `pnpm --filter @examverse/web budget` (`apps/web/scripts/bundle-budget.mjs`) reads the
Turbopack build output (`build-manifest.json` root files + each route's client-reference manifest), gzips each
route's first-load chunks and fails if any route exceeds its budget by more than 0 KB; CI runs it after the build.
Raising a budget needs an ADR.

## 4. API budgets (server time, load-test environment)

| Endpoint group | p50 | p95 | p99 | Payload |
| --- | --- | --- | --- | --- |
| `GET /attempts/{id}/questions?from=&count=` (cached, ≤ 10 questions) | ≤ 80 ms | ≤ 300 ms | ≤ 600 ms | ≤ 20 KB |
| `PUT /attempts/{id}/responses/{qid}` (autosave) | ≤ 120 ms | ≤ 500 ms | ≤ 1 s | ≤ 2 KB request |
| `POST /attempts/{id}/submit` | ≤ 500 ms | ≤ 2 s | ≤ 4 s | — |
| Public question list / search | ≤ 150 ms | ≤ 400 ms | ≤ 800 ms | ≤ 100 KB, page ≤ 50 |
| Analytics endpoints | ≤ 300 ms | ≤ 800 ms | ≤ 1.5 s | precomputed snapshots |
| Auth (login) | — | ≤ 800 ms | — | dominated by Argon2id (~250 ms by design) |

DB: no query without an index on its filter; statement timeout 5 s (api) / 2 s (exam pool); N+1 detection test in CI
(query count assertions on list endpoints).

## 5. Rendering rules

- Server components by default; client components only for interaction.
- Lists over 100 items virtualised; question palette for up to 200 questions renders ≤ 250 DOM nodes.
- Images: `next/image`, explicit dimensions, AVIF/WebP, lazy below the fold.
- Long equations scroll inside their own container; no layout shift when KaTeX loads (server-rendered).
- Prefetch the next question in a mock; never prefetch answer keys (none exist client-side).

## 6. Measurements

None yet. First measurements: end of M1 (shell), M2 (public pages), M6 (mock page and attempt APIs).
