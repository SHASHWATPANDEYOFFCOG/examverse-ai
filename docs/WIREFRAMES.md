# ExamVerse AI — Wireframes

Status: Milestone 0 draft · 14 December 2026 · Spec Part H (page compositions), I1 (responsive)
ASCII wireframes for mobile (360px), tablet (768px) and desktop (1280px). They fix structure and priority, not
pixels. Tokens and components are in `DESIGN_SYSTEM.md`. Numbers shown inside wireframes (counts, years, scores)
are **layout placeholders written as `NN`**, never real data.

Legend: `═══` strong primary rule · `───` hairline rule · `[ Button ]` · `( )` radio · `[ ]` checkbox ·
`▤` table · `◐ ● ○ ✕` status glyphs · `▾` disclosure · `⋮` menu.

---

## 1. Home `/`

### Mobile (360)

```
┌──────────────────────────────────┐
│ ▣ ExamVerse AI        हि  ☰      │  InstitutionalHeader (compact)
╞══════════════════════════════════╡
│ Prepare from verified previous-  │  H1, 2 lines max
│ year papers.                     │
│ [ 🔍 Search an exam, e.g. GATE ] │  ExamSearch (server typeahead)
│──────────────────────────────────│
│ 01 Exam categories               │  margin index → inline label
│ [Engineering][Banking][SSC][…] → │  chips strip, horizontal scroll
│──────────────────────────────────│
│ 02 Popular exams                 │
│ GATE CSE            Full support │  ruled rows, not cards
│ JEE Main          Catalogue only │
│ SSC CGL           Catalogue only │
│ [ All exams ]                    │
│──────────────────────────────────│
│ 03 Previous-year papers          │
│ GATE CSE  ▾ year                 │
│ NNNN  ● Verified                 │
│ NNNN  ◐ Under review             │
│ NNNN  ○ Not yet imported         │
│ Updated DD Mon YYYY              │  DataCompletenessNote
│──────────────────────────────────│
│ 04 How questions are analysed    │  short text + link to method page
│ 05 Chapter analytics preview     │  one small table, real data or
│    (only if data exists)         │  hidden; never a decorative chart
│ 06 Mock tests      [ Start ]     │
│ 07 Platform statistics           │  only real counts with basis,
│    (hidden until data exists)    │  else section omitted
╞══════════════════════════════════╡
│ Privacy · Terms · Copyright &    │  Footer (primary-deep)
│ takedown · Grievance officer     │
│ Independent service; not        │
│ affiliated with any exam body.   │
└──────────────────────────────────┘
```

### Tablet (768)

```
┌────────────────────────────────────────────────────────┐
│ ▣ ExamVerse AI   Exams  Features  Pricing   हि  Sign in │
╞════════════════════════════════════════════════════════╡
│ Prepare from verified previous-year papers.             │
│ [ 🔍 Search an exam                         ] [Search]  │
│────────────────────────────────────────────────────────│
│ Categories (2-col list)   │ Popular exams (ruled list) │
│ Engineering        ›      │ GATE CSE      Full support │
│ Banking            ›      │ JEE Main    Catalogue only │
│ …                         │ …                          │
│────────────────────────────────────────────────────────│
│ Previous-year paper explorer: ▤ years × papers (scroll) │
│ Analysis method · Chapter preview · Mocks (stacked)     │
╞════════════════════════════════════════════════════════╡
│ Footer: policies in two columns                         │
└────────────────────────────────────────────────────────┘
```

### Desktop (1280)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ▣ ExamVerse AI   Exams  Features  Pricing  About      [🔍 Search exams ] हि  Sign in │
╞══════════════════════════════════════════════════════════════════════════════╡
│ 01 │ Prepare from verified previous-year papers.          │ Paper explorer     │
│ 02 │ Questions classified against official syllabi,      │ Exam [GATE CSE ▾]  │
│ 03 │ with every source and status shown.                 │ ▤ Year  Status     │
│ 04 │ [ 🔍 Search an exam                       ]          │ NNNN ● Verified    │
│ 05 │──────────────────────────────────────────────────── │ NNNN ◐ Review      │
│ 06 │ Exam categories          │ Popular exams            │ NNNN ○ Not yet     │
│    │ Engineering · Banking ·  │ GATE CSE   Full support  │ Updated DD Mon     │
│    │ SSC · Railways · Defence │ …                        │                    │
│    │──────────────────────────────────────────────────── │                    │
│    │ How questions are analysed (text, 3 ruled steps)    │                    │
│    │ Chapter analytics preview (table + completeness)    │                    │
│    │ Mock tests: modes list + [ Build a mock ]           │                    │
╞══════════════════════════════════════════════════════════════════════════════╡
│ Footer: About · Privacy · Terms · Copyright & takedown · Grievance officer     │
└──────────────────────────────────────────────────────────────────────────────┘
```
Margin index (01–06) is sticky on desktop.

---

## 2. Exam explorer `/exams/[slug]`

### Mobile

```
┌──────────────────────────────────┐
│ ‹ Exams   GATE CSE         ⋮     │
╞══════════════════════════════════╡
│ GATE — Computer Science and IT   │ H1
│ Conducting body: <from record>   │
│ Full support · English           │
│ [Syllabus][Papers][Subjects][…]→ │ section strip (margin index)
│──────────────────────────────────│
│ Exam information                 │
│ Duration NNN min · Marks NNN     │ from exam_patterns
│ Marking: +1/+2, −⅓/−⅔ (MCQ) ▾    │ from config, expandable
│──────────────────────────────────│
│ Year availability                │
│ NNNN · CS1   ● Verified          │ stacked list on mobile
│   NN of NN questions verified    │
│ NNNN · CS2   ◐ Under review      │
│ NNNN · CS    ○ Not available     │
│ Legend ▾                         │
│──────────────────────────────────│
│ Syllabus overview  ▾ (tree)      │
│ Subject breakdown  (table)       │
│ DataCompletenessNote             │
└──────────────────────────────────┘
```

### Tablet (768, portrait)

```
┌────────────────────────────────────────────────────────┐
│ ‹ Exams   GATE CSE                       Status: Full  │
│ Organising body (text) · Pattern: NN Q · NNN min       │
╞════════════════════════════════════════════════════════╡
│ Paper availability (scrolls horizontally)              │
│ Year ▏ Set 1 ▕ Set 2 ▕ Key ▕ Status                     │
│ YYYY ▏  ●    ▕  ◐    ▕ ●   ▕ VERIFIED / UNDER_REVIEW    │ sticky Year column
│ …                                                      │
│────────────────────────────────────────────────────────│
│ Syllabus (tree)            │ Subject weight table      │
│ ▸ Subject                  │ Subject  Qs  Marks  ▤     │
│ ▸ Subject                  │ …                         │
│────────────────────────────────────────────────────────│
│ ⚠ DataCompletenessNote (NN of NN papers)               │
│ [Practise questions]   [Build a mock]                  │
└────────────────────────────────────────────────────────┘
```

### Desktop

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Header                                                                        │
╞══════════════════════════════════════════════════════════════════════════════╡
│ Exams › Engineering › GATE CSE                                                │
│ GATE — Computer Science and IT            [ Practise questions ] [ Build mock ]│
│───────────────┬──────────────────────────────────────────────────────────────│
│ Categories    │ 01 Information  ▤ pattern, sections, marking (from DB)        │
│ Engineering ▾ │ 02 Syllabus     tree (left) | selected node detail (right)    │
│  GATE CSE  •  │ 03 Papers       ▤ Year | Paper | Shift/Set | Status | Qs | Key │
│  GATE ECE     │                    sticky header, status glyph + text         │
│ Banking ›     │ 04 Subjects     ▤ subject | published Qs | years covered      │
│ SSC ›         │ 05 Coverage note DataCompletenessNote (full)                  │
└───────────────┴──────────────────────────────────────────────────────────────┘
```

---

## 3. PYQ question bank `/dashboard/questions` and `/practice/[questionId]`

`/practice/chapter/[chapterId]` uses the same list + question layout, pre-filtered to one chapter, with a progress
strip (NN of NN attempted) above the list.

### Mobile — list

```
┌──────────────────────────────────┐
│ Questions          [Filters (3)] │ filters open a bottom sheet
│ GATE CSE · OS · 2015–2026        │ active filter summary
│──────────────────────────────────│
│ Q NN · NNNN CS1 · MCQ  ● Official│
│ A process executes the code …    │ 2-line stem preview
│ Operating Systems › Scheduling   │
│ ☆ Bookmark                       │
│──────────────────────────────────│
│ …                                │
│ [ Load more ]                    │ cursor pagination
└──────────────────────────────────┘
```

### Mobile — question (`/practice/[id]`)

```
┌──────────────────────────────────┐
│ ‹ Back   NNNN · CS1 · Q NN   ☆ ⋮ │
│ ● Official PYQ · ◆ Verified      │ OriginBadge + verification
╞══════════════════════════════════╡
│ Question text 18px, 1.65 lh      │ QuestionViewer (reading mode)
│ … $\sum_{i=1}^{n} …$ ←scroll→    │ long maths scrolls in place
│ [diagram, tap to zoom; alt text] │
│──────────────────────────────────│
│ ( ) A  option text               │ 48px rows
│ ( ) B  option text               │
│ ( ) C  option text               │
│ ( ) D  option text               │
│──────────────────────────────────│
│ Source: <attribution text>       │ SourceAttribution
├──────────────────────────────────┤
│ [ Check answer ]    ‹ Prev Next ›│ sticky bottom bar
└──────────────────────────────────┘
After check: result line (✓ Correct / ✕ Incorrect with text), Official key badge,
SolutionViewer: Official → Licensed → Expert-verified → AI-generated (labelled).
```

### Tablet (1024 landscape; portrait 768 behaves like mobile with a wider reading column)

```
┌──────────────────────┬─────────────────────────────────────────┐
│ Filters ▾  (sheet)   │ Q NN · Subject › Chapter · YYYY Set N   │
│ 🔍 search             │ OriginBadge  SourceAttribution          │
│──────────────────────│─────────────────────────────────────────│
│ ▸ Q stem preview…    │ Question text (18px), KaTeX scrolls     │
│   YYYY · MCQ · ●     │ inside its own box                      │
│ ▸ Q stem preview…    │ (A) option                              │
│   YYYY · NAT · ◐     │ (B) option                              │
│ ▸ …                  │ (C) option   (D) option                 │
│ [Load more]          │ [Check answer] [Bookmark] [Note]        │
│                      │ Solution (labelled by origin) ▾         │
└──────────────────────┴─────────────────────────────────────────┘
  list 40%                question 60%
```

### Desktop

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Header                                                                        │
╞═══════════════╤══════════════════════════════════════════╤═══════════════════╡
│ Filters       │ NNNN · CS1 · Q NN · MCQ · N marks        │ Chapter           │
│ Exam ▾        │ ● Official PYQ  ◆ Verified        ☆  ⋮   │ Scheduling        │
│ Subject ▾     │──────────────────────────────────────────│ Questions NN      │
│ Chapter ▾     │ Question text (max 72ch, 18px)           │ ▤ list (virtual)  │
│ Topic ▾       │ ( ) A …                                  │ › Q NN  NNNN      │
│ Years ▭–▭     │ ( ) B …                                  │ › Q NN  NNNN      │
│ Type [ ] MCQ  │ ( ) C …                                  │ …                 │
│      [ ] MSQ  │ ( ) D …                                  │                   │
│      [ ] NAT  │ [ Check answer ]        ‹ Previous  Next ›│ Related (confirmed│
│ Origin [ ] …  │──────────────────────────────────────────│ repetition only)  │
│ [Apply][Reset]│ Solutions (after check)                  │ NEAR: NNNN Q NN   │
│               │ Source attribution                       │                   │
└───────────────┴──────────────────────────────────────────┴───────────────────┘
```

---

## 4. Mock test `/mock/[mockId]`

### Mobile (redesigned touch flow, not a shrunken desktop)

```
┌──────────────────────────────────┐
│ GATE CSE Mock     ⏱ 01:42:10     │ sticky top: title + timer (always visible)
│ Section: General Aptitude ▾      │ section switcher
│ Q 7 of 65 · 2 marks · MCQ        │
╞══════════════════════════════════╡
│ Question text 18px               │ scrolls
│ …                                │
│ ( ) A  option                    │ 48px targets
│ (•) B  option                    │
│ ( ) C  option                    │
│ ( ) D  option                    │
│                                  │
│ ✓ Saved 10:42:03                 │ save status (or "Waiting to sync: 2")
├──────────────────────────────────┤
│ [Mark ◆] [Clear] [Palette ▦]     │ sticky bottom action bar (2 rows)
│ [ ‹ Prev ]   [ Save & Next › ]   │ primary action largest, thumb zone
└──────────────────────────────────┘

Palette bottom sheet (tap ▦):
┌──────────────────────────────────┐
│ ▬  Questions · Section GA        │
│ ● Answered NN  ■ Not answered NN │ legend with glyphs + counts
│ ◆ Marked NN  ◆✓ Ans+marked NN    │
│ □ Not visited NN                 │
│ [ 1●][ 2●][ 3■][ 4◆][ 5□] …      │ 48px cells, 5 per row
│ [ Submit test ]                  │
└──────────────────────────────────┘
```

### Tablet

Landscape (1024): desktop split layout with a narrower palette column. Portrait (768): mobile flow with a wider
reading column, palette as a right side sheet, single-row action bar.

```
Portrait 768                                   Landscape 1024
┌──────────────────────────────────────┐       ┌────────────────────────────────┬───────────────┐
│ GATE CSE · Section 1     ⏱ HH:MM:SS  │       │ Q NN of NN        ⏱ HH:MM:SS   │ Palette        │
│ Saved ✓ (or "Saved on this device")  │       │ Question text                  │ ① ② ③ ④ ⑤      │
╞══════════════════════════════════════╡       │ (A) …                          │ ⑥ ⑦ ⑧ ⑨ ⑩      │
│ Q NN of NN          [☰ Palette]      │       │ (B) …                          │ … (5 columns)  │
│ Question text (18–20px)              │       │ (C) …                          │ Legend ● ◐ ○ ⚑ │
│ (A) option  — 48px rows              │       │ (D) …                          │                │
│ (B) option                           │       ├────────────────────────────────┤ [Submit test]  │
│ (C) option                           │       │ [Clear] [⚑ Mark] [‹ Prev] [Save & Next ›]       │
│ (D) option                           │       └────────────────────────────────┴───────────────┘
╞══════════════════════════════════════╡
│ [Clear] [⚑ Mark] [‹ Prev] [Next ›]   │ single-row action bar, 48px targets
└──────────────────────────────────────┘
```

### Desktop

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ GATE CSE Mock — Full length                 ⏱ 01:42:10   [ Submit test ]     │
│ Sections: [General Aptitude] [Computer Science]                               │
╞════════════════════════════════════════════════════╤═════════════════════════╡
│ Q 7 · 2 marks · MCQ · −0.66 for wrong               │ Candidate: <display name>│
│────────────────────────────────────────────────────│ Palette — Section GA     │
│ Question text (72ch)                                │ [1●][2●][3■][4◆][5□]    │
│                                                     │ [6□][7▣][8□][9□][10□]   │
│ ( ) A …                                             │ Legend                  │
│ (•) B …                                             │ ● Answered     NN       │
│ ( ) C …                                             │ ■ Not answered NN       │
│ ( ) D …                                             │ ◆ Marked       NN       │
│                                                     │ ◆✓ Ans+marked  NN       │
│                                                     │ □ Not visited  NN       │
│────────────────────────────────────────────────────│ Sync: ✓ all saved       │
│ [Mark for review & next] [Clear response]  [‹ Prev] [Save & Next ›]           │
└──────────────────────────────────────────────────────────────────────────────┘
Keyboard: 1–9 select option, N/P next/prev, M mark, C clear, ? shortcuts dialog.
Submit dialog: counts per status per section, "You have NN unanswered", [Cancel] [Submit].
Taken-over state: full-width banner "This attempt continues on another device" + [Take over here].
Offline state: banner "Offline — answers are saved on this device and will sync" + pending count.
```

---

## 5. Results `/mock/[mockId]/result/[attemptId]`

### Mobile

```
┌──────────────────────────────────┐
│ ‹ Mocks   Result                 │
╞══════════════════════════════════╡
│ Score  NN.NN / NN                │ large tabular numerals
│ ✓ NN correct  ✕ NN incorrect     │
│ ○ NN unattempted  −N.NN negative │
│ Accuracy NN%  Time NN:NN         │
│ Percentile: not shown — fewer    │ only with real comparison group
│ than NNN attempts                │
│──────────────────────────────────│
│ By subject ▤ (stacked rows)      │
│ By chapter ▤ ▾                   │
│ Suggested revision topics        │ deterministic list
│──────────────────────────────────│
│ Review questions                 │
│ [All][Incorrect][Unattempted][◆] │
│ Q1 ✕ your B · key C   › open     │
└──────────────────────────────────┘
Question review: QuestionViewer (review mode) + your answer, correct answer, time
spent, SolutionViewer with origin labels. Withdrawn content: "This question is no
longer available (rights withdrawn). Your score is unchanged."
```

### Tablet (768)

```
┌────────────────────────────────────────────────────────┐
│ Result · GATE CSE Mock NN        Submitted DD Mon YYYY │
╞════════════════════════════════════════════════════════╡
│ Score NN.NN / NN   Correct NN  Wrong NN  Unattempted NN │
│ Negative marks −N.NN · Time used HH:MM                 │
│────────────────────────────────────────────────────────│
│ Subject table: Subject │ Attempted │ Correct │ Marks   │
│ Chapter table (collapsed ▾)                            │
│ Time per question: [bar chart] + "Show as table ▾"     │
╞════════════════════════════════════════════════════════╡
│ Question review (filter: All · Wrong · Marked)         │
│ Q1 ✓  Q2 ✗  Q3 —  …   → opens review panel below       │
│ Your answer · Correct answer · Solution (origin label) │
│ "Content withdrawn" notice where rights changed        │
└────────────────────────────────────────────────────────┘
```

### Desktop

Left column score summary + subject/chapter tables; right column question review list with an inline review panel;
time analysis as a bar chart **with** its table alternative below.

---

## 6. Analytics `/dashboard/analytics` and exam analytics

### Mobile

```
┌──────────────────────────────────┐
│ Analytics     [Mine][Exam]       │ segmented control
╞══════════════════════════════════╡
│ Exam: GATE CSE ▾  Years ▭–▭      │
│ ⚠ Insufficient data: NN of NN    │ DataCompletenessNote (warning)
│ papers verified (NNNN–NNNN)      │
│──────────────────────────────────│
│ Chapter distribution             │
│ [bar chart, labelled axes]       │
│ Show as table ▾                  │ text alternative
│──────────────────────────────────│
│ Repetition (confirmed links)     │
│ EXACT NN · NEAR NN · CONCEPT NN  │
│──────────────────────────────────│
│ Mine: accuracy by subject ▤      │
│ Weak topics (list, deterministic)│
│ Progress over time (line + table)│
└──────────────────────────────────┘
```

### Desktop

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Filters: Exam ▾ Years ▭–▭ Subject ▾ Chapter ▾ Topic ▾ Type ▾      [Apply]    │
│ DataCompletenessNote: NN papers · NNNN–NNNN · NN% classified · updated DD Mon │
╞════════════════════════════════════╤═════════════════════════════════════════╡
│ Chapter distribution (bar)         │ Year-wise trend (line, selected topic)  │
│ [table toggle]                     │ [table toggle]                          │
│────────────────────────────────────┼─────────────────────────────────────────│
│ Topic × year heatmap (SVG, values  │ Repetition: confirmed EXACT/NEAR/CONCEPT│
│ on focus, low-sample hatching)     │ ▤ pairs list (links only if both public)│
│────────────────────────────────────┴─────────────────────────────────────────│
│ Difficulty & marks distribution (reviewer-approved only) ▤                    │
└──────────────────────────────────────────────────────────────────────────────┘
Restrained colours: single-hue sequential scale (primary tints) for magnitude;
diverging only for accuracy above/below the student's own mean.
```

### Tablet (768)

```
┌────────────────────────────────────────────────────────┐
│ Analytics          [Mine][Exam]    Exam: GATE CSE ▾    │
│ Years ▭–▭                                              │
│ ⚠ DataCompletenessNote: NN of NN papers verified       │
╞════════════════════════════════════════════════════════╡
│ Chapter distribution  [bar chart, full width]          │
│ Show as table ▾                                        │
│────────────────────────────────────────────────────────│
│ Year-wise trend       [line chart, full width]         │
│ Show as table ▾                                        │
│────────────────────────────────────────────────────────│
│ Repetition (confirmed): EXACT NN · NEAR NN · CONCEPT NN│
│────────────────────────────────────────────────────────│
│ Mine: accuracy by subject ▤ · Weak topics (list)       │
└────────────────────────────────────────────────────────┘
```
One chart per row, tables collapsed by default. Exam analytics shown only when `analytics.public_exam.enabled` is on
(or to staff).

---

## 7. Admin review `/admin/review`

### Desktop (primary target)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Admin ▸ Review    Queue: [Extraction ▾]  Doc ▾  Confidence ▾  Reason ▾  NN open│
╞═══════════════════════════════════════╤══════════════════════════════════════╡
│ Page 4 of 18   [−][+] [fit]  ‹ ›      │ Item 27 · Q.27 · confidence 0.62 ⚠    │
│ ┌───────────────────────────────────┐ │ Reasons: SEGMENTATION_UNCERTAIN       │
│ │  page image                        │ │ Type [MCQ ▾]                         │
│ │  ┌─stem (1)────────────────┐       │ │ Stem (Markdown + LaTeX)  [preview]   │
│ │  └─────────────────────────┘       │ │ ┌──────────────────────────────────┐ │
│ │  ┌A (2)┐ ┌B (3)┐ ┌C (4)┐ ┌D (5)┐   │ │ │ …                                │ │
│ │  └─────┘ └─────┘ └─────┘ └─────┘   │ │ └──────────────────────────────────┘ │
│ │  ┌figure (6)┐                      │ │ Options [+]  A … B … C … D …         │
│ └───────────────────────────────────┘ │ Answer (typed): (•)C  Key: C (final)  │
│ Boxes labelled by number + role;       │ Figure: alt text required [       ]  │
│ click box ↔ focuses field              │ OCR: text layer · Provenance ▾       │
│                                        │ [Reject…] [Split] [Merge ↑] [Edit & approve] [Approve]│
╞═══════════════════════════════════════╧══════════════════════════════════════╡
│ Shortcuts: A approve · E edit · R reject · J/K next/prev · ? help             │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Tablet

Landscape (1024): same split at 50/50 with a collapsible page pane. Portrait (768): tabs.

```
Portrait 768
┌────────────────────────────────────────────────────────┐
│ Review queue › Extracted question  NN of NN   [Claim]  │
│ Reason: LOW_CONFIDENCE_OCR · Exam · YYYY Set N p.NN    │
│ [ Page ] [ Extraction ]   ← tabs                       │
╞════════════════════════════════════════════════════════╡
│ (Page tab) page image with highlighted bounding box,   │
│ pinch-zoom                                             │
│ (Extraction tab) editable stem, options, key, topics,  │
│ low-confidence fields marked ⚠                         │
╞════════════════════════════════════════════════════════╡
│ [Reject…]  [Edit & approve]  [Approve]                 │
└────────────────────────────────────────────────────────┘
```

### Mobile

Read-only queue list with item status; opening an item shows the extraction and a notice: "Reviewing needs a tablet or
desktop screen." (Spec allows admin to be desktop-first; review on a phone risks errors.)

---

## 8. Responsive rules applied to all pages

- No horizontal page scroll at any width from 320px. Only tables (sticky first column) and maths blocks scroll inside
  their own containers.
- 200% zoom: content reflows to the mobile layout; the mock action bar wraps to two rows; nothing overlaps.
- Landscape phones: mock timer and actions stay visible; the question area scrolls between them.
- Focus order follows visual order; skip link "Skip to main content" on every page.
