# Frontend rules

Applies to: `apps/web/**/*`, `packages/ui/**/*`.

- Use design tokens from `packages/ui` only. No raw hex values, ad-hoc spacing or one-off button styles.
- Server components by default; client components only where interaction needs them. Keep the mock page's JS within its budget.
- Never load large question sets into the browser: server-side search and pagination; virtualise long lists.
- Every page and component has loading (skeleton), empty, error, success, disabled and offline states.
- Accessibility: semantic HTML, labelled inputs, visible focus, full keyboard use, accessible dialogs, live-region
  error announcements, KaTeX with MathML output, alt text, chart text alternatives, `prefers-reduced-motion`.
- Colour is never the only signal (palette states also use shape or text).
- Hindi text uses `lang="hi"` so Noto Sans Devanagari applies.
- Answer keys and solutions are never requested or cached client-side for a live attempt unless the mock mode allows it.
- Never put tokens, private answer keys or live-attempt data in Cache Storage. Clear IndexedDB and caches on logout.
- iOS has no Background Sync: sync on app open, focus and reconnect.
- Test UI changes at 360px, 768px and 1280px at minimum; the full matrix (spec Part I1) before a milestone ends.
