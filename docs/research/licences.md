# Research: licences and dependencies

Three components named in the original specs carry licences or status that conflict with the rule against AGPL in a proprietary deployment: PyMuPDF, MinIO and Redis 8. Each has a permissive replacement. Checked 14 December 2026.

## Findings that changed the stack

**PyMuPDF.** PyMuPDF and the MuPDF engine under it are dual-licensed: GNU AGPL-3.0, or a paid commercial licence from Artifex. Using it in a closed-source web service without that licence would require releasing the whole application under AGPL. Decision: use pypdf and pypdfium2; buy an Artifex licence only if benchmarks show PyMuPDF is clearly needed. ([MuPDF licence](https://mupdf.readthedocs.io/en/1.27.0/license.html), [PyMuPDF about](https://pymupdf.readthedocs.io/en/latest/about.html))

**MinIO.** MinIO moved from Apache-2.0 to AGPL-3.0 in 2021, stripped the admin console from the community edition in mid-2025, stopped publishing binaries and Docker images in October 2025, declared maintenance mode on 3 December 2025, and archived the repository on 12 February 2026. Decision: managed S3-compatible storage in production; choose a local emulator that passes the licence gate. ([InfoQ](https://www.infoq.com/news/2025/12/minio-s3-api-alternatives), [Pigsty blog](https://blog.vonng.com/en/db/minio-resurrect/))

**Redis.** Redis up to 7.2 was BSD-3; 7.4 moved to RSALv2/SSPLv1; Redis 8 (GA May 2025) offers a choice of RSALv2, SSPLv1 or AGPLv3. Valkey, the Linux Foundation fork, stays BSD-3 and is wire-compatible. Decision: Valkey, or a managed Redis-compatible service. ([Redis licences](https://redis.io/legal/licenses/), [Redis on Valkey](https://redis.io/blog/what-is-valkey/))

## Dependency register (starting point)

| Component | Licence | Verdict |
| --- | --- | --- |
| Next.js | MIT | Use latest 16.x patch |
| PaddleOCR 3.x (PP-OCRv5, PP-StructureV3) | Apache-2.0 | Use; check each model weight's card |
| Docling | MIT | Use for layout, reading order and tables |
| BGE-M3 embeddings | MIT | Use (1024-dim, multilingual, 8192-token input) |
| pgvector | PostgreSQL licence | Use 0.8+ |
| Valkey | BSD-3 | Use |
| pypdf / pypdfium2 | BSD / Apache-2.0 | Use |
| PyMuPDF | AGPL-3.0 or commercial | Avoid unless licensed |
| MinIO community | AGPL-3.0, archived | Avoid |
| Redis 8 | RSALv2 / SSPLv1 / AGPLv3 | Needs written approval |
| Grafana (self-hosted) | AGPL-3.0 | Grafana Cloud, or unmodified separate service with approval |
| Sentry (self-hosted) | FSL-1.1 (web app), SDKs permissive | Use Sentry SaaS; SDKs fine |
| k6 | AGPL-3.0 | Developer tool only; never shipped. Locust is an alternative |
| ClamAV | GPL | Separate container, not linked |

Grafana Labs relicensed Grafana, Loki and Tempo to AGPLv3 in 2021 ([Grafana licensing](https://grafana.com/licensing/)). Sentry's web app code uses FSL-1.1-Apache-2.0 while most other Sentry code is Apache-2.0 ([Sentry licensing](https://open.sentry.io/licensing)). Grafana's community forum states that internal use of open-source k6 for load testing needs no paid licence ([k6 forum](https://community.k6.io/t/k6-licensing-agplv3/395/2)).

## Not verified (check before use)

- Package name and licence of Motion (formerly Framer Motion).
- Serwist or another maintained Next.js service-worker toolkit.
- Licence of each PP-FormulaNet weight file (the PaddleOCR LaTeX OCR card on Hugging Face lists Apache-2.0).
- Licence of any local S3 emulator chosen for development.
- Licence of each open-weight LLM pulled through Ollama.
