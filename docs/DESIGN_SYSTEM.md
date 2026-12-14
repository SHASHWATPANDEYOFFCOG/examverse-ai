# ExamVerse AI — Design system

Status: Milestone 0 draft · 14 December 2026 · Spec Part H, I3; wireframes in `WIREFRAMES.md`
Implemented in `packages/ui` (tokens as CSS custom properties + Tailwind theme; components on Radix primitives and
copied shadcn/ui sources). Apps may use only these tokens (no raw hex, ad-hoc spacing or one-off buttons).

## 1. Identity

**Character:** the calm, ordered credibility of an examination hall notice board and a university registrar's
office, set with modern editorial typography. Quiet ivory paper, deep ink-blue structure, a single saffron thread used
sparingly for attention. Information is ruled and tabulated rather than floated in cards.

**Recognisable without the logo by:**

1. **The ruled frame.** Pages are built on thin horizontal rules (1px `border-default`) and a strong 3px
   `primary` rule under the institutional header — like a printed register. Sections are separated by rules and
   whitespace, not boxes and shadows.
2. **The margin index.** Long pages (exam explorer, analytics, results) carry a left "margin index": small
   numbered section labels (`01 Syllabus`, `02 Papers`…) in tabular figures, sticky on desktop, a horizontal scroll
   strip on mobile.
3. **The status ledger.** Coverage, verification and rights statuses always appear as a short label with a shape glyph
   (● ◐ ○ ◆ ▲ ✕) in a fixed column, like ledger marks — never colour alone.
4. **Tabular numerals everywhere** numbers are compared (years, marks, counts, timers).
5. **The saffron thread:** one accent use per view at most outside the mock palette (e.g. the "marked for review"
   state, the current-section marker, the active tab underline).

**Wordmark:** "ExamVerse" set in Inter Semibold with a custom ligature-free tracking (−1%), followed by a small
`AI` set in the same family at 60% size in a 1px-ruled box. An original mark — a square folio with a single horizontal
rule and corner fold — may accompany it. **No** government emblem, seal, lion capital, tricolour treatment, chakra,
"official" phrasing or any affiliation implication. Footer states: "ExamVerse AI is an independent service and is not
affiliated with any examination authority."

## 2. Colour tokens

### 2.1 Light theme (default; spec values)

| Token | Hex | Use |
| --- | --- | --- |
| `primary` | #17365D | Header band, primary buttons, links, focus ring |
| `primary-deep` | #102943 | Footer, pressed primary, active nav |
| `surface-page` | #F5F3ED | Page background (ivory) |
| `surface-content` | #FFFFFF | Question panels, tables, dialogs |
| `accent` | #D99A36 | **Fill only**: marked-for-review palette cell, current-section marker, active-tab underline |
| `success` | #287653 | Correct, verified (text, icons, fills with white text) |
| `neutral-soft` | #E7EDF2 | Dividers, table stripes, subtle fills |
| `text` | #263445 | Body text |
| `text-muted` | #657487 | Metadata **on `surface-content` only** |
| `error` | #B64242 | Errors, incorrect (text, icons, fills with white text) |
| `warning` | #C28A2D | **Fill/icon only** (partial data, insufficient-data banners' left rule) |

### 2.2 Derived tokens (added because measured contrast requires them)

| Token | Hex | Why |
| --- | --- | --- |
| `text-muted-page` | #5C6A7C | `text-muted` on `surface-page` measures 4.30:1 (fails AA for normal text); this measures 4.97:1 on page, 5.52 on white, 4.67 on `neutral-soft` |
| `warning-text` | #8A5A12 | `warning` as text measures 3.01:1 on white; this measures 5.91 on white, 5.33 on page |
| `accent-text` / `accent-border` | #7A4E0F | `accent` as text measures 2.43:1; used for any accent-coloured text and as a 1.5px border around accent fills so the component meets 3:1 non-text contrast (7.18 on white) |
| `border-default` | #D5DBE2 | Rules and input borders (decorative rules); inputs additionally use `border-strong` |
| `border-strong` | #8592A3 | Input borders and control outlines (≥ 3:1 on white — verify in M1 tokens test) |
| `focus-ring` | `primary` 2px + 2px offset on `surface-content`/`surface-page` | 12.19 / 10.99 :1 |

### 2.3 Measured contrast (WCAG 2.x formula; script `scripts/contrast.py` added in M1 and run in CI)

| Foreground on background | Ratio | Verdict |
| --- | --- | --- |
| text on content / page / neutral-soft | 12.65 / 11.40 / 10.72 | AA, AAA |
| text-muted on content | 4.77 | AA normal text |
| text-muted on page | 4.30 | **Fails** normal text → use `text-muted-page` |
| primary on content / page | 12.19 / 10.99 | AA, AAA |
| white on primary / primary-deep | 12.19 / 14.79 | AA, AAA |
| success on content / page; white on success | 5.52 / 4.97 / 5.52 | AA |
| error on content / page; white on error | 5.46 / 4.92 / 5.46 | AA |
| warning on content / page | 3.01 / 2.72 | **Fails as text** → `warning-text` (5.91 / 5.33) |
| accent on content | 2.43 | **Fails as text** → `accent-text` (7.18) |
| text on accent fill / primary-deep on accent | 5.20 / 6.07 | AA (label text inside accent cells uses `primary-deep`) |
| accent fill vs page (non-text) | 2.19 | Below 3:1 → accent fills always carry `accent-border` |

### 2.4 Dark theme (optional; own tokens, not inverted)

| Token | Hex | Measured |
| --- | --- | --- |
| `surface-page` | #0F1722 | — |
| `surface-content` | #172231 | — |
| `surface-raised` | #1E2B3C | — |
| `text` | #E6EAF0 | 14.92 page / 13.28 content / 11.86 raised |
| `text-muted` | #A7B3C2 | 8.47 / 7.54 / 6.73 |
| `primary` (links, focus) | #8FB6E8 | 8.60 page / 7.65 content |
| `primary-solid` (buttons, white text) | #2F5F94 | white on it 6.59 |
| `accent` | #E2AC57 | 7.84 on content; text on accent uses #1A1207 (9.06) |
| `success` | #6CC59A | 7.71 on content |
| `error` | #F08A8A | 6.65 on content |
| `warning` | #E6B562 | 8.51 on content |
| `neutral-soft` | #2A3A4E | text 9.59, muted 5.44 on it |

Dark theme ships only after its own axe and visual-regression pass (M8 at the latest). The mock-test interface
supports it because long sessions at night are common.

## 3. Typography

| Role | Family | Size (mobile → desktop) | Weight | Line height |
| --- | --- | --- | --- | --- |
| Display (home hero line only) | Inter | 28 → 40px | 600 | 1.2 |
| H1 | Inter | 24 → 32px | 600 | 1.25 |
| H2 | Inter | 20 → 24px | 600 | 1.3 |
| H3 | Inter | 17 → 19px | 600 | 1.4 |
| Body | Inter | 16px (user-adjustable 15–17) | 400 | 1.6 |
| **Question text** | Inter / Noto Sans Devanagari | **18px default** (user range 17–20) | 400 | 1.65 |
| Option text | same | question size − 1px | 400 | 1.55 |
| Explanation | same | 16–17px, max 70ch | 400 | 1.7 |
| Metadata / labels | Inter | 14px (never below 13px; 13px only for table secondary lines) | 500 | 1.45 |
| Data tables | Inter, `font-variant-numeric: tabular-nums` | 14–15px | 400/500 | 1.45 |
| Timer | Inter tabular | 20px mobile, 22px desktop | 600 | 1 |

- Families: **Inter** (Latin) and **Noto Sans Devanagari** (Hindi), both OFL-1.1, self-hosted via `next/font`
  with `font-display: swap`, subset to Latin + Latin-ext and Devanagari. Two families only. Fallback stack:
  `system-ui, "Segoe UI", Roboto, sans-serif` / `"Nirmala UI", "Mangal", sans-serif`.
- Selection by `lang`: `:lang(hi) { font-family: var(--font-devanagari) }`; Devanagari gets +1px size and line height 1.75
  because its glyph proportions differ.
- No weights below 400, no decorative faces, no uppercase runs longer than two words (small caps not used).
- KaTeX: `font-size: 1em` relative to surrounding text; display maths scrolls horizontally inside its own container
  with a visible scroll shadow; MathML output (`output: 'htmlAndMathml'`), `trust: false`, `strict: 'warn'`.
- User settings: font size (S/M/L/XL mapping question 17/18/19/20px), reading density (comfortable/compact spacing),
  theme (light/dark/system), language (en/hi). Stored in `users.ui_preferences` and mirrored in localStorage.

## 4. Space, radius, borders, elevation

- **Spacing scale (4px base):** 0, 2, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80. Tailwind theme restricted to these.
- **Radius:** `r-sm` 4px (inputs, badges, palette cells), `r-md` 8px (buttons, panels, dialogs), `r-lg` 12px (bottom
  sheets' top corners only). No pills except status chips (`r-sm`).
- **Borders over shadows:** default separation is a 1px rule. Shadows only for overlays: `shadow-overlay`
  (0 8px 24px rgba(16,41,67,0.16)) on dialogs, menus, bottom sheets. No gradients, glass, neon, glows.
- **Layout grid:** 4 columns (mobile, 16px gutters, 16px margins), 8 columns (tablet, 24px gutters), 12 columns
  (desktop, 24px gutters, max content width 1200px; reading column max 72ch).
- **Breakpoints (fluid ranges, spec I1):** `xs` 320, `sm` 375, `md` 768, `lg` 1024, `xl` 1440.
- **Touch targets:** minimum 44×44px for primary touch controls (mock action bar, palette cells on mobile 48×48);
  WCAG 2.2 minimum 24×24 everywhere else.

## 5. Motion

- Durations: 120ms (button feedback, toggles), 180ms (accordions, tabs), 220ms (dialogs, sheets), 300ms max for chart
  entrance. Easing `cubic-bezier(0.2, 0, 0, 1)`.
- Allowed: page fade (≤ 150ms), dialog/sheet transitions, accordion height, progress bars, skeleton shimmer (static
  under reduced motion), chart entrance once.
- Forbidden: continuous background motion, parallax, 3D, delays > 100ms before content, animated counters on statistics.
- `prefers-reduced-motion: reduce` → all transitions become instant opacity changes; skeletons static.
- **Mock test: no decorative animation at all.** Only instant state changes and a non-animated progress indicator.
- Library: CSS transitions by default; Motion (`motion` package) only for sheets/dialog presence where CSS is not enough.

## 6. Iconography and imagery

Lucide icons at 16/20/24px, 1.5px stroke, always paired with a text label except universally understood controls
(close, search, menu) which get `aria-label`. No decorative icons in headings, no 3D illustrations, no stock photos of
students. Diagrams in questions are content, rendered at native resolution with alt text.

## 7. Components

Every component ships: tokens only; variants; sizes; and the states **default, hover, focus-visible, active, disabled,
loading (skeleton), empty, error, success, offline** where meaningful; keyboard behaviour; ARIA; tests (Vitest + Testing
Library + axe) and a story/example page (`/dev/components`, dev builds only).

### 7.1 Foundations

| Component | Variants | Notes |
| --- | --- | --- |
| `Button` | primary, secondary (outline), tertiary (text), danger; sizes sm/md/lg | Loading state keeps width, shows spinner + "Saving…" text; disabled uses `aria-disabled` with reason tooltip |
| `Input`, `Textarea`, `Select`, `Combobox`, `Checkbox`, `Radio`, `Switch` | default/error | Label always visible; error text linked via `aria-describedby`; errors announced in a polite live region |
| `Dialog`, `AlertDialog`, `Sheet` (bottom sheet on mobile) | — | Radix; focus trap and return; `Esc` closes non-critical dialogs |
| `Table` | dense, comfortable; stacked (mobile) / scroll with sticky first column | Sortable headers with `aria-sort`; row selection for bulk actions |
| `Tabs`, `Accordion`, `Breadcrumbs`, `Pagination` (cursor: "Load more" + "Next"), `Toast` (polite), `Banner` (info/warning/error/success), `Skeleton`, `EmptyState`, `ErrorState` (retry + request id), `StatusLabel` (glyph + text) | | |

### 7.2 Product components (spec Part H list)

| Component | Purpose | Key variants / states |
| --- | --- | --- |
| `InstitutionalHeader` | Wordmark, primary nav, search, language switch, account | public / student / admin; compact on mobile with menu sheet; offline badge slot |
| `ExamSearch` | Server-side typeahead for exams | loading, no results, offline (searches cached catalogue) |
| `ExamCategoryNavigation` | Category tree (Engineering, Banking, SSC, Defence, Teaching, Civil Services, State PSC…) | sidebar (desktop), chips strip (mobile) |
| `ExaminationCard` | Exam entry in lists — a **ruled row**, not a floating card | catalogue-only vs full support badge |
| `YearAvailabilityTable` | Years × papers coverage with `CoverageStatusBadge` | sticky year column; stacked list on mobile |
| `CoverageStatusBadge` | NOT_AVAILABLE ○, NOT_YET_IMPORTED ◌, EXTRACTION_FAILED ✕, UNDER_REVIEW ◐, PARTIALLY_AVAILABLE ◑, VERIFIED ● | glyph + text always; colour secondary |
| `DataCompletenessNote` | "Based on NN of NN papers (YYYY–YYYY), NN% classified, updated DD Mon YYYY" (placeholders; real values only from data) + insufficient-data warning | compact (inline), full (block with explanation) |
| `SyllabusExplorer` | Subject → chapter → topic → subtopic tree with published counts | expandable tree (ARIA tree pattern), search within |
| `SubjectNavigation` | Horizontal subject switcher | |
| `ChapterFrequencyTable` | Chapter × year counts from verified records | with completeness note; table is the chart's text alternative |
| `QuestionViewer` | Stem, passage, assets, maths, options, metadata | reading / practice / mock / review modes; language toggle when translations exist; long maths scroll containers |
| `QuestionOption` | One option | MCQ radio, MSQ checkbox, match/matrix grid cell, NAT input; states selected/correct/incorrect (review) — correctness shown with icon + text, not colour alone |
| `QuestionPalette` | Mock navigation grid | states: not visited (□ outline), not answered (■ error-outlined with "!"), answered (● success fill), marked (◆ accent fill + border), answered & marked (◆ with ✓); arrow-key navigation; grid on desktop, bottom sheet on mobile; legend always available |
| `ExamTimer` | Server-synced countdown | normal, warning (≤ 5 min: `warning-text` + "5 min left" text), critical (≤ 1 min), paused-offline indicator; screen-reader announcements at 30/15/5/1 min only |
| `MockTestToolbar` | Save & Next, Mark for Review, Clear, Previous/Next, Submit | desktop bar under question; mobile sticky bottom action bar |
| `SolutionViewer` | Solutions grouped by category | ordering OFFICIAL → LICENSED → EXPERT_VERIFIED → AI_GENERATED |
| `OfficialAnswerBadge` | "Official key (final)" / "(provisional)" | dropped/bonus variants |
| `AIGeneratedSolutionLabel` | "AI-generated, not official" with model provenance on demand | unverified / expert-verified (still shows AI origin) |
| `RepetitionIndicator` | EXACT / NEAR / CONCEPT relation with link to the other question | confirmed only in public; unverified shown to staff with "unverified" |
| `SourceAttribution` | Source name, licence, attribution text | open / licensed / official permission / own work |
| `LicenseStatus` | Rights status chip for admin | ten statuses with glyphs |
| `ChapterAnalytics` | Chapter distribution chart + table | Recharts bar; table alternative; completeness note mandatory |
| `PerformanceHeatmap` | Topic × attempt accuracy | custom SVG; each cell has value text on focus/hover and a table alternative; diverging scale with shape markers for low sample size |
| `AdminReviewTable` | Dense queue table with filters, bulk actions | claim/unclaim, keyboard row navigation |
| `DocumentUploadPanel` | Chunked upload with mode and rights selection | progress per file, per-stage status, retry, rejected-file reasons |
| `OfflineIndicator` | Online/offline state | banner on change, persistent chip while offline |
| `SyncStatus` | Pending items count, last sync, retry | idle, syncing, error with retry, all synced |
| `DemoDataLabel` | "Demo data" | mandatory on every demo record and on pages that contain any |
| `OriginBadge` | Official PYQ / Licensed / Expert-verified / AI-generated / Private upload | glyph + text |

## 8. Page-level states

Every page defines: **loading** (route-level skeleton that matches the final layout, no layout shift), **empty**
(explains why and the next action, e.g. "No published questions yet for this chapter — coverage is under review"),
**error** (plain message, retry, request id for support), **success** (toasts for actions; inline confirmation for
saves), **disabled** (reason shown), **offline** (cached content marked "saved copy", actions that need the network
disabled with explanation; mock attempts continue with queued answers).

## 9. Content style

- Sentence case for headings and buttons. Plain verbs on buttons ("Start mock", "Save and next").
- Never claim completeness: numbers are always accompanied by their basis.
- Hindi UI strings are written (or reviewed) by a fluent speaker, not machine-translated without review.
- No exclamation marks in system messages; no emojis.

## 10. Design review checklist (spec Part H)

Real product feel · distinct identity · comfort for long study · trust · natural mobile use · readable questions ·
useful tables · realistic exam environment · predictable navigation · every interaction working · consistency ·
nothing that looks generically AI-generated. The `design-reviewer` agent runs this per page; failures are fixed and re-tested.
