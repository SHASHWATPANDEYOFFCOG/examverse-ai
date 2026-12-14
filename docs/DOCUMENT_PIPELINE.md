# ExamVerse AI — Document pipeline

Status: Milestone 0 draft · 14 December 2026 · Spec Parts F1, F2, E2–E5; research `ai-and-documents.md`
Built in Milestone 3 (stages 1–13, 16–17) and Milestone 4 (stages 14–15 fully; M3 ships them as pass-through stubs
that queue items for manual classification so the pipeline is end-to-end from M3).

## 1. Inputs and modes

**Formats** (one `DocumentParser` per format, registered by detected MIME type):

| Format | Detected MIME | Parser | Notes |
| --- | --- | --- | --- |
| PDF (text or scanned) | `application/pdf` | `PdfParser`: pypdf (structure, metadata, encryption check) + pypdfium2 (render pages, text with positions) | Encrypted PDFs rejected unless owner password-free and permissions allow extraction |
| DOCX | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | `DocxParser` (python-docx) + render via LibreOffice → PDF for page images | |
| DOC | `application/msword` | LibreOffice headless (separate process, sandboxed, no network) → DOCX/PDF, then as above | |
| TXT, Markdown | `text/plain`, `text/markdown` | `TextParser` (charset detection, NFC) | No page images; provenance uses line ranges |
| CSV, XLSX | `text/csv`, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` | `TabularParser` (pandas/openpyxl, formulas not evaluated, macros ignored) | For structured imports (answer keys, bulk question sheets with a documented template) |
| JPG/JPEG, PNG, TIFF | `image/*` | `ImageParser` (Pillow; multi-page TIFF → pages; EXIF stripped) | OCR always |

**Processing modes** (spec F1): A private personal (student) / A admin-private, B admin import, C public domain / open
licence, D licensed commercial. The mode is chosen at upload; unknown rights force A (or admin-private). Mode changes
happen only through the rights workflow (CONTENT_RIGHTS_POLICY §3) and are audited. Storage prefixes separate modes:
`originals/private/{user_id}/…` vs `originals/admin/{source_id}/…`; derived artefacts mirror the prefix.

## 2. Stages

Each stage is a Celery task, idempotent (keyed by `job_id + stage + pipeline_version`), with saved checkpoint in
`document_extraction_jobs.stage_checkpoint`. Stage outputs are persisted before the next stage is enqueued.

| # | Stage | Queue | What it does | Persists | Fails to |
| --- | --- | --- | --- | --- | --- |
| 1 | `UPLOAD` | (API) | Chunked multipart upload to a quarantine prefix via pre-signed part URLs; size limits enforced at initiate and complete | `document_uploads` row | `REJECTED_SIZE` |
| 2 | `VALIDATE` | extraction | Magic-byte detection (puremagic/libmagic) must match an allowed type and the declared type family; PDF/Office structural sanity (page count limit, no JavaScript/embedded files acted upon, zip-bomb ratio limits for Office/XLSX) | `detected_mime`, `page_count` | `REJECTED_TYPE` |
| 3 | `MALWARE_SCAN` | extraction | Stream the object to ClamAV (clamd INSTREAM) in its isolated container; signatures updated daily | `malware_scan_result` | `REJECTED_MALWARE` (object deleted from quarantine, audit entry) |
| 4 | `CHECKSUM` | extraction | SHA-256; duplicate detection per uploader and (admin) globally | `sha256`, `duplicate_of_id` | — (duplicate is a warning; admin may cancel) |
| 5 | `STORE_ORIGINAL` | extraction | Copy from quarantine to the mode prefix in the originals bucket, object lock/versioning on; original never modified | `object_key` | retry |
| 6 | `RIGHTS_INTAKE` | (UI + API) | Link or create `question_sources` record: owner, licence, permission evidence, site-policy text+URL+date. Mode A: implicit `PERSONAL_PRIVATE_USE` source. Admin uploads cannot proceed past this stage without a source; status may stay `PRIVATE_PROCESSING_ONLY` | `source_id` | waits in `AWAITING_RIGHTS_INTAKE` |
| 7 | `METADATA` | extraction | PDF info, producer, creation date, language detection on sample text | job checkpoint | retry |
| 8 | `TEXT_OR_OCR` | ocr | Per page: pypdfium2 text with char boxes; quality score (chars/area, garbage-glyph ratio, `(cid:` artefacts, Devanagari shaping check). `GOOD` → keep text layer; `POOR`/`NONE` → render at 300 DPI and OCR with PaddleOCR PP-OCRv5 (English + Devanagari models); Tesseract fallback when PaddleOCR fails or confidence < threshold | `document_pages.text_blocks`, `ocr_engine`, `ocr_confidence`, page image (150 DPI WebP for review) | page-level `OCR_FAILED` flag; job continues |
| 9 | `LAYOUT` | ocr | Docling (or PP-StructureV3 — benchmark decides, ADR-017) for reading order, tables (TableFormer), figures; figure and diagram crops saved | `layout_regions`, crops in derived bucket | retry, then `LAYOUT_DEGRADED` (falls back to text order) |
| 10 | `FORMULAS` | ocr | PP-FormulaNet on formula regions → LaTeX; KaTeX parse check; failing formulas kept as image + flagged | LaTeX in region data | flags only |
| 11 | `SEGMENT` | extraction | Question boundary detection with per-authority rules from config (`config/extraction/<authority>.yaml`: numbering regex, option markers, section headers, marks patterns, NAT cues); options, answers, explanations, passages; LLM fallback (AI gateway, structured output) only for regions the rules cannot segment, content-only, quoted as untrusted | `document_extracted_questions` (raw) | items flagged `SEGMENTATION_UNCERTAIN` |
| 12 | `KEY_ALIGN` | extraction | Match official key file(s) for the same paper/shift/set by question number; record provisional vs final; dropped/bonus lists; NAT ranges parsed | `aligned_key`, `key_alignment_status` | `CONFLICT`/`MISSING` flagged |
| 13 | `NORMALISE` | extraction | Unicode NFC, Devanagari normalisation (nukta, ZWJ/ZWNJ handling), numbering, whitespace, LaTeX canonical form (macro expansion, spacing, `\left/\right` normalisation); `content_hash` for EXACT detection | `normalised` | — |
| 14 | `CLASSIFY` | ai | Classification engine (AI_GATEWAY §9) | `ai_classifications` | deferred if budget/provider unavailable — never blocks review |
| 15 | `SIMILARITY` | embeddings / similarity | BGE-M3 embeddings, MinHash, structural compare, kNN against verified bank; document-to-PYQ matches | `question_embeddings`, `document_question_matches` | deferred |
| 16 | `REVIEW` | (UI) | Side-by-side review (§5) | decisions, promotions to `questions` (DRAFT) | items stay pending |
| 17 | `RIGHTS_PUBLICATION` | (UI) | Rights validation and publication approval (CONTENT_RIGHTS_POLICY) | publication status | blocked unless rights allow |

Mode A uploads skip stage 17 entirely (never publishable) and run 14–15 only for matching/personal practice.

## 3. Job state machine

```mermaid
stateDiagram-v2
  [*] --> UPLOADING
  UPLOADING --> VALIDATING: complete
  UPLOADING --> REJECTED: size/abort
  VALIDATING --> SCANNING
  VALIDATING --> REJECTED: type mismatch
  SCANNING --> CHECKSUMMING
  SCANNING --> REJECTED: infected
  SCANNING --> SCANNING: scanner unavailable (retry with backoff)
  CHECKSUMMING --> STORING
  STORING --> AWAITING_RIGHTS_INTAKE: admin upload without source
  STORING --> EXTRACTING: source present
  AWAITING_RIGHTS_INTAKE --> EXTRACTING: source linked
  EXTRACTING --> ENRICHING: stages 7-13 done
  ENRICHING --> IN_REVIEW: stages 14-15 done or deferred
  IN_REVIEW --> REVIEWED: all items decided
  REVIEWED --> PUBLISHED_PARTIAL: some items published
  REVIEWED --> CLOSED: private/mode A or nothing publishable
  EXTRACTING --> FAILED: max retries at a stage
  ENRICHING --> FAILED
  FAILED --> EXTRACTING: admin retry from stage
  PUBLISHED_PARTIAL --> CLOSED
  REJECTED --> [*]
  CLOSED --> [*]
```

`current_stage` records the exact stage inside `EXTRACTING`/`ENRICHING`. `FAILED` keeps `last_error_code` (no content).

## 4. Retries and failure handling

- Retries: exponential backoff with full jitter (base 10 s, cap 10 min), max 5 per stage (OCR: 3 per page, then the
  page is flagged and the job continues).
- Hard time limits per stage (e.g. OCR 120 s per page, layout 300 s per document chunk of 20 pages).
- `acks_late=True`, `reject_on_worker_lost=True`: a killed worker's task is redelivered and resumes from checkpoint.
- Dead-letter queue: tasks exceeding retries are routed to `dlq.<queue>`, the job becomes `FAILED`, an admin alert is
  raised, the original stays stored.
- Large PDFs: pages processed in chunks of 20 with per-chunk checkpoints; progress = completed pages / total.
- Batch uploads: each file is its own job; the batch view aggregates.

## 5. Review UI (`/admin/review`)

Desktop/tablet layout (WIREFRAMES §Admin review):

- Left: page image (zoom, pan, page switcher) with bounding boxes for stem, each option, figures and key — colour **and**
  label per role; clicking a field highlights its box and vice versa.
- Right: editable extracted question — type selector (changes the typed answer form), stem (Markdown + LaTeX live
  preview with KaTeX), options (add/remove/reorder; any count), answer (typed form; NAT ranges/tolerances),
  passage link, assets with required alt text, aligned key with conflict banner, low-confidence reasons, OCR engine
  and confidence, provenance.
- Actions: Approve, Edit & approve, Reject (reason required), Split, Merge with previous, Skip. Keyboard shortcuts
  (`A`, `E`, `R`, `J/K` next/prev) listed in a help dialog.
- Queue filters: document, confidence band, reason, type. Claiming an item locks it for 15 minutes.
- Every decision is written to `content_review_history` and the audit log; reviewer corrections are exported nightly as
  regression cases for the gold set.

## 6. Provenance (never discarded)

For every extracted item: original file (object key + SHA-256), page numbers, bounding boxes per role (PDF points with
page size), extracted text, image references, OCR engine + version + confidence, extraction method, pipeline version,
stage history with timestamps, reviewer decisions. Promoted questions keep a `question_provenance` row per source page.

## 7. Accuracy gold set

- Location: `tests/goldset/` — page images or PDFs **only from legally usable material** (ExamVerse-authored mock
  papers typeset to mimic exam layouts, public-domain or openly licensed material with recorded licences, and official
  papers only once permission is recorded). Each sample has an `expected.json` (questions, options, keys, boxes with
  tolerance) and a `LICENCE.md` with its rights evidence.
- Coverage targets for M3: English born-digital, English scanned (synthetic scan artefacts), Hindi born-digital,
  Hindi scanned, formula-heavy, table-heavy, diagram-heavy, two-column layouts, NAT and MSQ formats.
- Metrics per category: question boundary F1, option text character error rate, formula exact-match after
  normalisation, key alignment accuracy, OCR CER/WER for Devanagari and Latin.
- CI job `goldset` runs on every change to `apps/worker/**/extraction|ocr|layout` and nightly; results stored as an
  artefact and summarised in `docs/milestones/`. Thresholds start at the measured baseline in M3 and may only go up
  (a drop fails CI). No accuracy number is claimed anywhere until it has been measured on this set.

## 8. Security of the pipeline

- Upload: size limits, chunked, quarantine prefix, magic bytes, ClamAV, no execution of macros/scripts; LibreOffice
  and parsers run in the worker container with no outbound network (egress denied except to object storage, DB, Valkey,
  and the AI gateway worker for the `ai` queue only).
- Decompression and page-count limits (e.g. 2,000 pages admin, 300 pages student) against bombs.
- Text sent to models is quoted untrusted data (AI_GATEWAY §8). Mode A content of minors never goes to cloud LLMs.
- Signed URLs for page images (5 min) and originals (admin only, 5 min, audited).
