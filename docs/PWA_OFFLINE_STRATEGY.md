# ExamVerse AI — PWA and offline strategy

Status: Milestone 0 draft · 14 December 2026 · Spec Part I2 · research `platform-and-data.md`
Libraries: Serwist (`serwist` + `@serwist/turbopack`, MIT) for the service worker, `idb` (ISC, ADR-019) for IndexedDB.
Risk R7 — **closed in M1** (ADR-031): `@serwist/turbopack` builds `src/sw/sw.ts` with esbuild at `next build` and
serves it at `/serwist/sw.js` (scope `/`). E2E (`tests/e2e/specs/pwa.spec.ts`) proves install, the offline page, and that
signed-in browsing leaves only hashed static assets and `/offline` in Cache Storage. The fallback (a separate esbuild
entry with `serwist` core) is no longer needed.

## 1. Two modes, never mixed

| | Offline practice | Server-authoritative exam session |
| --- | --- | --- |
| Timer | Local, informational | Server `deadline_at` is the only truth |
| Answer keys | Included in the downloaded practice pack (only for rights-cleared, practice-mode content) | **Never** sent to the client before submission |
| Storage | IndexedDB `packs`, `practice_answers` | IndexedDB `attempt_queue` (unacknowledged writes only) |
| Scoring | Local, labelled "practice score" | Server only |
| Network loss | Fully usable | Answers queue locally; UI shows "Saved on this device — will sync"; server accepts within the disconnection grace window (spec G1) |

The UI labels both modes explicitly; a practice pack can never be converted into an exam attempt.

## 2. Caching rules

| Content | Strategy | Store |
| --- | --- | --- |
| Static assets (hashed JS/CSS/fonts/icons) | Cache-first, versioned precache | Cache Storage `static-v{build}` |
| App shell + offline fallback page | Precache | Cache Storage |
| Public rights-cleared pages and API (`/api/v1/questions` public, exams) | Network-first with a 3 s timeout, falling back to cache only while offline; max 200 entries, entries older than 24 h deleted; on reconnect the client deletes cached items listed by `GET /api/v1/rights/withdrawn?since=` | Cache Storage `public-v{n}` |
| Authenticated API | Network-only (no Cache Storage); the app writes what it needs into IndexedDB explicitly | — |
| Live attempt data | Network-only; unacknowledged writes in IndexedDB only | IndexedDB |
| Tokens | Never in Cache Storage or IndexedDB (HttpOnly cookies only) | — |

Offline packs expire (`expires_at`, at most 7 days, per CONTENT_RIGHTS_POLICY §5) and include their rights snapshot; on reconnect the client checks
`/api/v1/offline-packs/{id}/status` and deletes packs whose content was taken down or expired.

## 3. IndexedDB schema (`examverse` database, versioned)

| Store | Key | Contents |
| --- | --- | --- |
| `packs` | pack id | Pack metadata, version, `expires_at`, rights snapshot |
| `pack_questions` | [pack id, question id] | Rendered question, options, practice solution |
| `practice_answers` | uuid | Local practice answers + sync status |
| `bookmarks`, `notes` | uuid | With server `version` for conflict detection |
| `sync_queue` | autoincrement | Pending mutations: method, path, body, `Idempotency-Key`, attempts, next retry |
| `attempt_queue` | [attempt id, question id] | Latest unacknowledged response with `seq` |
| `meta` | key | user id (to detect account switch), schema version |

## 4. Sync

- Triggers: app open, `visibilitychange` to visible, `online` event, every 15 s while a queue is non-empty and online,
  and Background Sync where supported (Chromium). iOS Safari has no Background Sync: the app syncs on open/focus/online
  and shows pending items.
- Backoff: 1 s, 2 s, 4 s … max 60 s with jitter; never drops an item; after 10 failures shows a "Could not sync"
  banner with retry and export options.
- Conflicts: bookmarks/notes use `If-Match` with the server version; on 412 the user sees both versions and chooses.
  Attempt answers use `seq`: the server rejects older seq (409) and the client discards that stale entry only after
  reading the server's current value for the question.
- The UI always shows: offline indicator, pending count, last sync time.

## 5. Install, update, logout

- Manifest: name, short name, icons 192/512 + maskable, Apple touch icon, `theme_color` #17365D, `background_color`
  #F5F3ED, `display: standalone`, start URL `/dashboard`.
- Android/desktop: custom install button driven by `beforeinstallprompt`. iOS: an "Add to Home Screen" help sheet (no
  install event exists). Web push on iOS only for installed apps on iOS 16.4+.
- Update: new service worker waits; the app shows "A new version is available — Reload". **Never** activate a new
  worker or reload while a mock attempt is in progress.
- Logout: clear all IndexedDB stores and user caches, `Clear-Site-Data: "cache", "storage"` on the logout response,
  unregister push subscription. If `attempt_queue` is non-empty, logout first tries to sync and warns the user.

## 6. Storage limits and eviction

- Call `navigator.storage.persist()` after the first pack download (user action); show the result.
- Before downloading a pack, check `navigator.storage.estimate()`; handle `QuotaExceededError` with a clear message.
- Safari may evict script-writable storage for sites unused for about seven days; installed apps fare better but are
  not guaranteed. The offline page tells users packs may need re-downloading; the server stays the source of truth.

## 7. Tests (M7)

Playwright with `context.setOffline(true)`: practice pack offline, queue + replay, conflict dialog, logout clearing,
update banner suppressed during attempt; WebKit runs for iOS-like behaviour (Background Sync absent).
Manual checks on a real iPhone and Android device before M8.
