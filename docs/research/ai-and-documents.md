# Research: AI providers and document intelligence

Both cloud providers now support schema-enforced JSON output that maps directly to Pydantic models, and the open-source document stack (PaddleOCR, Docling, BGE-M3, pgvector) is mature and permissively licensed, so most processing can run locally with LLMs reserved for hard cases.

## Cloud LLM providers

**OpenAI.** The Responses API accepts text, image and file inputs and supports Structured Outputs: setting a JSON Schema text format makes the model follow the schema, and refusals are detectable in code. The Python and JS SDKs accept Pydantic and Zod schemas directly. OpenAI's docs recommend Structured Outputs over the older JSON mode. Model names change often (the docs currently point new projects to a gpt-5.x model), so keep model ids in config. ([Structured outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs), [Responses API reference](https://developers.openai.com/api/reference/resources/responses/methods/create.md))

**Google Gemini.** The Google Gen AI SDK (`google-genai` for Python, `@google/genai` for JS) supports JSON Schema-constrained output, with Pydantic and Zod schema support, through both `generateContent` and the newer Interactions API. The current docs show gemini-3.x model ids. ([Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output), [generateContent version](https://ai.google.dev/gemini-api/docs/generate-content/structured-output))

**Terms.** Gemini's additional terms bar use in services likely to be accessed by under-18s, and unpaid-tier content may be used by Google to improve its products. OpenAI asks for zero data retention when children's personal data is processed. See the legal tab.

**Gateway design notes**

- Normalise both providers to one internal request/response type; translate Pydantic models to each provider's schema dialect and re-validate the response locally anyway (providers support subsets of JSON Schema).
- Cache by (task, provider, model, prompt version, input hash).
- Record token usage from each response for cost tracking; keep a per-model price table in the database, updated by an admin.
- Use only paid tiers for production data.

## Document processing

| Need | Recommended | Why |
| --- | --- | --- |
| PDF text with positions, page rendering | pypdfium2 + pypdf | Permissive; avoids AGPL PyMuPDF |
| Layout, reading order, tables | Docling, or PaddleOCR PP-StructureV3 | Docling is MIT, runs locally, uses DocLayNet layout and TableFormer table models; PP-StructureV3 is Apache-2.0 |
| OCR (English, Hindi) | PaddleOCR 3.x (PP-OCRv5; Devanagari recognition model); Tesseract fallback | Apache-2.0; PP-OCRv5 multilingual models cover 100+ languages including Devanagari |
| Formulas to LaTeX | PaddleOCR PP-FormulaNet models | Published benchmarks show PP-FormulaNet-L beating UniMERNet and older LaTeX-OCR on accuracy |
| Embeddings | BGE-M3 | MIT; multilingual; dense, sparse and multi-vector retrieval; 1024 dims; 8192-token input |
| Vector search | pgvector 0.8+ | HNSW with iterative index scans fixes filtered queries returning too few results |

Sources: [PaddleOCR 3.0 technical report](https://arxiv.org/abs/2507.05595), [PaddleOCR on PyPI](https://pypi.org/project/PaddleOCR/), [Docling technical report](https://arxiv.org/abs/2501.17887), [PP-FormulaNet paper](https://arxiv.org/html/2503.18382v1), [PaddleOCR LaTeX OCR model card](https://huggingface.co/PaddlePaddle/LaTeX_OCR_rec/blob/5acc3549b089f3ba5d3c45a0d6126454cde36b51/README.md), [BGE-M3 model card](https://huggingface.co/BAAI/bge-m3/blob/d5ab3da48ec596cd78a50b27e52c7211b49d870f/README.md), [pgvector 0.8.0 release](https://www.postgresql.org/about/news/pgvector-080-released-2952).

**pgvector tips.** Use HNSW with cosine distance; consider `halfvec` to halve storage for 1024-dim vectors; enable `hnsw.iterative_scan` for queries filtered by exam or rights status; benchmark exact search first, since an exact scan on a filtered subset can beat the index and gives full recall.

**Pipeline design notes**

- Try embedded text first; OCR only pages with little or garbled text. That is faster and avoids OCR errors on born-digital PDFs.
- Store page images at a fixed DPI with bounding boxes so reviewers see the source next to the extraction.
- Question boundary detection for exam PDFs is mostly rule-based (question numbering patterns, option markers, section headers per authority) with an LLM fallback for messy layouts; keep rules per exam authority in config.
- Build a gold set of hand-verified pages per exam (English and Hindi, born-digital and scanned) and track extraction accuracy on it in CI.
