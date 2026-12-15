# Content, rights and AI-output rules (spec Parts E, F, G)

Applies to: `apps/api/**/questions/**/*`, `apps/api/**/rights/**/*`, `apps/api/**/documents/**/*`, `apps/api/**/mocks/**/*`, `apps/api/**/analytics/**/*`, `apps/worker/**/*`.

- Default rights status is `RIGHTS_UNKNOWN`: private processing only. Public read paths (pages, search, mocks,
  exports, sitemaps, API) must filter by allowed, unexpired rights status, and a test must prove it.
- Private uploads (mode A) never become public, shared or part of the bank.
- Keep provenance for every extracted item: original file, page, bounding boxes, OCR engine and confidence, history.
- Solutions carry a category (OFFICIAL, LICENSED, EXPERT_VERIFIED, AI_GENERATED). AI answers that disagree with the
  official key flag the question for review. Numerical answers are checked deterministically where possible.
- Similarity categories stay distinct: EXACT, NEAR, CONCEPT, RELATED, NO_MATCH. Unverified links never count in analytics.
- Classification may only use ids from the active syllabus taxonomy; unknown topics become reviewer suggestions.
- Analytics use verified records only and always return completeness, years covered and last-updated metadata.
- Document text sent to a model is wrapped as quoted data with an instruction to ignore commands inside it;
  model output is schema-validated before use.
