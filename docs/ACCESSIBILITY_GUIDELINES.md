# ExamVerse AI — Accessibility guidelines

Status: Milestone 0 draft · 14 December 2026 · Spec Part I3 · standard: WCAG 2.2 Level AA
Colour contrast values and tokens: `DESIGN_SYSTEM.md`. Test plan: `TEST_STRATEGY.md` §7.

## 1. Rules for every page

- Semantic HTML first; ARIA only where no native element exists. Landmarks: `header`, `nav`, `main`, `footer`; one
  `h1`; heading levels never skip.
- Every form field has a visible `<label>`; errors are linked with `aria-describedby` and announced via a polite live
  region; the first invalid field receives focus on submit.
- Visible focus on every interactive element (2 px outline in `focus-ring`, ≥ 3:1 against adjacent colours,
  never removed). Focus is not obscured by sticky headers or the mobile action bar (WCAG 2.4.11).
- Target size ≥ 24×24 CSS px (WCAG 2.5.8); primary mock controls ≥ 44×44.
- No information by colour alone: status ledger glyphs + text accompany colour.
- `lang` on `html` and on each content block (`hi` for Hindi content).
- Respect `prefers-reduced-motion`: no non-essential motion; no auto-playing animation.
- Content reflows at 320 px and 400% zoom without two-dimensional scrolling, except maths and data tables, which scroll
  inside their own labelled container.
- Dragging is never the only way (WCAG 2.5.7): match-the-following uses select menus/buttons.
- Authentication does not require cognitive tests (WCAG 3.3.8): paste allowed in password and OTP fields.

## 2. Mock test specifics

- Question palette: a grid with roving tabindex; arrow keys move, Enter opens; each cell's accessible name includes
  number and status ("Question 12, answered, marked for review").
- Keyboard shortcuts (N next, P previous, M mark, C clear) listed in a help dialog, active only when focus is not in a
  text field, and can be turned off (WCAG 2.1.4).
- Timer: visually persistent; announced via live region at 30, 15, 5 and 1 minutes remaining — never every second.
- Time extension accommodations configurable per mock where the exam's rules allow.
- Submit confirmation is a dialog with focus trap, summary of unanswered/marked questions, and return of focus on close.
- Network/sync status changes announced politely ("Answer saved", "Saved on this device, will sync").

## 3. Maths, images, charts

- KaTeX renders MathML (`output: 'htmlAndMathml'`) so screen readers read equations.
- Every diagram/image has alt text; complex diagrams have a long description; extraction review requires alt text
  before publication.
- Every chart has a text summary and a data table alternative; colour palettes checked for colour-blind safety.

## 4. Dialogs and menus

Radix primitives (focus trap, Escape to close, focus return, `aria-modal`). Toasts never hold the only copy of
important information and do not auto-dismiss errors.

## 5. Testing

Automated: axe (zero serious/critical) on every page and state in CI; keyboard-only Playwright journeys.
Manual before M8: NVDA + Firefox/Chrome (Windows), VoiceOver (macOS Safari, iOS Safari), TalkBack (Android Chrome),
200%/400% zoom, Windows high-contrast mode. Findings recorded in the M8 report with status.
