# Testing rules

Applies to: `**/tests/**/*`, `**/*.test.ts`, `**/*.test.tsx`, `**/test_*.py`.

- Integration tests run against real PostgreSQL (with pgvector) and Valkey in containers, not mocks of them.
- Never weaken, skip or delete a failing test to make a build pass. Fix the code, or report the failure.
- Test data for documents comes only from legally usable material; never commit copyrighted papers or books as fixtures
  without a recorded permission.
- Every question type needs store, render, answer and score tests. Every role needs authorisation tests.
- Mock engine tests must cover: refresh recovery, duplicate submit, stale autosave version, time-out auto-submit,
  second-device takeover, and AI/OCR outage during a live attempt.
- AI tests use recorded responses in CI; live provider smoke tests run separately and are clearly marked.
