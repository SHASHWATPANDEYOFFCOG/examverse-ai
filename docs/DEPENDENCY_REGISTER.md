# ExamVerse AI — Dependency register

Date checked: **14 December 2026**. Every row was read from the official registry or repository on that date
(npm registry, PyPI JSON, GitHub, Docker Hub, Hugging Face, Ollama registry). Full evidence with source URLs,
release dates and the OSV advisory query: `docs/research/dependency-verification-2026-12-14.md`.
OSV returned no known advisories for the latest versions of the 101 npm/PyPI packages checked; services, images and
C libraries were not covered by that query.

Verdicts follow `/licence-check`: **PASS** · **NEEDS APPROVAL** (owner's written approval; separate unmodified
process or dev tool only) · **REJECT** · **NOT RECOMMENDED** (licence fine, project deprecated).
Nothing is installed in Milestone 0. Each package is re-checked with `/licence-check` at the moment it is added, and
the CI licence scan (M1) fails the build on any licence not on the allow-list or the approved-exceptions list.

## 1. Platform versions (decided)

| Component | Version to use | Why |
| --- | --- | --- |
| Node.js | **24 LTS** (24.24.0 current; local machine has 24.14.0) | Next 16.5.1 needs ≥ 20.9 but Node 20 is EOL (30 Apr 2026); vitest 5 and the licence checker need ≥ 22.12 / ≥ 24 |
| pnpm | 12.29.0 | Owner decision; PASS (MIT) |
| TypeScript | **6.0.3 (pinned)** | 7.0.2 is latest, but typescript-eslint 8.75 and eslint-config-next 16.5.1 require `<6.1`; openapi-typescript peers `^5` (test before adopting) |
| Python | **3.13** for all Python images | paddlepaddle has wheels only up to cp313; one interpreter across api/worker images keeps the lockfile simple. 3.13 gets bugfix releases until Oct 2026, then security fixes only until Oct 2029; ADR-006 records the plan to move non-Paddle images to 3.14 if needed |
| uv | 0.13.15 | Owner decision; PASS (MIT/Apache-2.0). **Not installed on the development machine yet** |
| PostgreSQL | **18** (18.7) | Native `uuidv7()`, supported to Nov 2030; available on RDS and DO managed. 19.0 is one month old — wait for 19.1+ |
| pgvector | **1.0.0** (image `pgvector/pgvector:1.0.0-pg18`) | Changes defaults (HNSW iterative scan on by default; IVFFlat probes) — read upgrade notes in M4. Managed providers may lag (RDS PG17 has 0.8.6); design needs only ≥ 0.8 features |
| Valkey | 9.2.2 | BSD-3 |
| Docker | Docker Engine / Docker Desktop | **Not installed on the development machine** (open question Q2). Docker Desktop's licence terms for commercial use must be checked; alternatives: Docker Engine in WSL2, Podman (Apache-2.0) |

## 2. Frontend (npm)

| Package | Version | Licence | Verdict | Notes |
| --- | --- | --- | --- | --- |
| next | 16.5.1 | MIT | PASS | Monthly security releases — track |
| react / react-dom | 19.3.1 | MIT | PASS | |
| typescript | 6.0.3 (pinned) | Apache-2.0 | PASS | See §1 |
| tailwindcss | 4.3.5 | MIT | PASS | |
| shadcn (CLI; copied components) | 4.24.1 | MIT | PASS | Components copied into `packages/ui` |
| radix-ui / @radix-ui/* | 1.8.4 / e.g. dialog 1.3.4 | MIT | PASS | |
| lucide-react | 1.91.0 | ISC | PASS | |
| @tanstack/react-query | 5.108.7 | MIT | PASS | |
| react-hook-form | 7.93.0 | MIT | PASS | |
| zod | 4.6.7 | MIT | PASS | |
| @hookform/resolvers | 7.0.13 | MIT | PASS | Installed version (7.0.16 is younger than the 2-day `minimumReleaseAge`) |
| recharts | 3.11.3 | MIT | PASS | Needs `react-is` peer |
| katex | 0.19.1 | MIT | PASS (rechecked 16 Dec 2026: npm registry, OSV, github.com/KaTeX/KaTeX not archived) | Installed in M2 for server-side math rendering. `trust: false`, MathML output, `maxExpand`/`maxSize` limits. All six OSV advisories were fixed by 0.18.2. Only dependency: commander 15.1.0 (MIT) |
| motion | 15.0.2 | MIT | PASS | Confirmed current name of Framer Motion (same repo) |
| serwist + **@serwist/turbopack** | 9.6.0 | MIT | PASS (rechecked 15 Dec 2026, npm + OSV: no advisories) | Installed in M1 (dev dependencies: the worker is built at `next build`). Turbopack integration **proven** by the M1 spike (ADR-031, risk R7 closed). Pulls @serwist/build, /window, /utils (MIT), @swc/core 1.16.13 (Apache-2.0), kolorist (MIT), semver (ISC), browserslist (MIT), idb (ISC) |
| esbuild | 0.28.2 | MIT | PASS (checked 15 Dec 2026, OSV: none) | Peer of @serwist/turbopack; bundles the service worker at build time. Its install script is denied (`allowBuilds`, pnpm-workspace.yaml): the platform binary comes as an optional package, and it was verified to work without the script, as was @swc/core |
| idb | 8.0.4 | ISC | PASS | Chosen over Dexie for a smaller bundle (ADR-019); Dexie 4.4.7 Apache-2.0 also PASS |
| next-intl | 4.17.3 | MIT | PASS | en/hi |
| openapi-typescript / openapi-fetch | 7.13.0 / 0.17.0 | MIT | PASS | Peer `typescript ^5` — verify with TS 6 in M1; fallback: `@hey-api/openapi-ts` (licence-check first) |
| vitest | 5.1.2 | MIT | PASS (dev) | |
| @testing-library/react | 16.3.3 | MIT | PASS (dev) | |
| @playwright/test | 1.66.0 | Apache-2.0 | PASS (dev) | |
| @axe-core/playwright, axe-core | 4.14.1 | MPL-2.0 | PASS (dev, unmodified) | |
| eslint / typescript-eslint / eslint-config-next | 9.39.5 / 8.75.0 / 16.5.1 | MIT | PASS (dev) | ESLint 9: eslint-config-next 16.5.1's React plugins do not support ESLint 10 yet (checked 2026-12-15) |
| prettier | 3.10.2 | MIT | PASS (dev) | 3.10.3 blocked by `minimumReleaseAge` at install time |
| license-checker-rseidelsohn | 5.0.1 | BSD-3-Clause | PASS (dev) | CI licence scan for npm; needs Node ≥ 24 |
| Fonts: Inter, Noto Sans Devanagari | — | OFL-1.1 | PASS | OFL is permissive for embedding/self-hosting; record in ADR-018 (not on the literal allow-list) |
| @fontsource-variable/inter, @fontsource-variable/noto-sans-devanagari | 5.3.2 | OFL-1.1 (fonts), MIT (package) | PASS | Self-hosted fonts, no third-party font CDN |
| @radix-ui/react-slot | 1.5.3 | MIT | PASS | `asChild` on Button |
| @radix-ui/react-alert-dialog | 1.2.4 (published 2026-12-13) | MIT | PASS (checked 2026-12-15, npm + OSV: no advisories); **not used** | Evaluated for the confirmation dialog. Not installed: its scroll lock (react-remove-scroll → react-style-singleton) injects a `<style>` element that our nonce-only `style-src` blocks. The native `<dialog>` + `showModal()` is used instead (ADR-032) |
| class-variance-authority | 0.7.1 | Apache-2.0 | PASS | Variant styling in packages/ui |
| clsx / tailwind-merge | 2.1.1 / 3.7.3 | MIT | PASS | `cn()` helper |
| server-only | 0.0.1 | MIT | PASS | Build error if server modules are imported client-side |
| jsdom | 31.2.0 | MIT | PASS (dev) | Vitest DOM; wants Node ≥ 24.15 (local 24.14 works; CI uses current 24 LTS) |
| @vitejs/plugin-react | 6.3.1 | MIT | PASS (dev) | |
| @testing-library/jest-dom / user-event | 8.0.0 / 14.6.15 | MIT | PASS (dev) | |
| caniuse-lite (via next) | 1.0.30001833 | CC-BY-4.0 | PASS (data, attribution) | Allow-listed in `scripts/licence-allowlist.json` |
| lightningcss (via tailwind) | 1.33.0 | MPL-2.0 | PASS (build-time, unmodified) | Allow-listed |
| **sharp / @img/sharp-*** (optional dep of next) | 0.35.6 | Apache-2.0 **AND LGPL-3.0-or-later** (libvips binary) | NEEDS APPROVAL → **removed** | Only used by `next/image` optimisation, which ExamVerse does not use (`images.unoptimized: true`); removed with a pnpm override so it is not installed or shipped. Same reasoning as psycopg below |

The npm licence gate is `pnpm licence-scan` (not `pnpm licences`, which pnpm resolves to its own built-in `licenses` command) (`scripts/licence-scan-npm.mjs`): permissive licences pass; GPL/AGPL/SSPL/RSAL/FSL/BUSL and similar fail when they ship; anything else needs an entry with a reason in `scripts/licence-allowlist.json`.

## 3. Backend and workers (PyPI)

| Package | Version | Licence | Verdict | Notes |
| --- | --- | --- | --- | --- |
| fastapi | 0.168.0 | MIT | PASS | |
| pydantic / pydantic-settings | 2.14.4 / 2.16.4 | MIT | PASS | |
| sqlalchemy | 2.1.10 | MIT | PASS | async |
| alembic | 1.20.1 | MIT | PASS | Run with the async engine template (asyncpg) |
| uvicorn | 0.57.0 | BSD-3 | PASS | |
| **asyncpg** | 0.32.0 | Apache-2.0 | PASS | **Chosen driver** |
| psycopg 3 | 3.3.10 | LGPL-3.0-only | NEEDS APPROVAL → **not used** | Avoided by using asyncpg |
| celery | 5.7.0 | BSD-3 | PASS | |
| valkey (valkey-py) | 6.2.0 | MIT | PASS | Client for Valkey; Celery broker via redis-protocol transport |
| redis (redis-py client) | 8.2.0 | MIT | PASS (client only) | Only if Celery/kombu needs it; the Redis 8 **server** is rejected |
| argon2-cffi | 25.1.0 | MIT | PASS | Last release Jun 2025 — watch |
| pyotp | 2.12.5 | MIT | PASS | |
| pyjwt | 2.15.1 | MIT | PASS | Access-token JWTs (ES256) |
| pypdf | 7.3.1 | BSD-3 | PASS | |
| pypdfium2 | 5.15.2 | BSD-3 / Apache-2.0 (+ bundled PDFium licences) | PASS | Replaces PyMuPDF |
| docling (→ docling-slim[standard], docling-parse, docling-core, docling-ibm-models) | 2.159.0 | MIT | PASS | No PyMuPDF/GPL engine. docling-parse vendors FreeType (FTL: **attribution notice required** in About/licences page) |
| paddleocr / paddlex | 3.8.0 | Apache-2.0 | PASS, **but pulls python-bidi (LGPL)** | See §7 |
| paddlepaddle | 3.4.0 (Paddle index) / 3.3.1 (PyPI) | Apache-2.0 | PASS | cp313 max |
| python-bidi (transitive of paddlex) | 0.6.12 | LGPL | **NEEDS APPROVAL** | In-process compiled extension; unmodified, dynamically loaded. Required by every PaddleOCR install |
| pytesseract | 0.3.13 | Apache-2.0 | PASS | Wrapper around Tesseract binary; `tesserocr` 2.13.0 (MIT) is the alternative |
| python-docx / openpyxl / pandas | 1.2.0 / 3.1.5 / 3.1.2 | MIT / MIT / BSD-3 | PASS | openpyxl slow release cadence — watch |
| opencv-python-headless | 5.1.0.95 | Apache-2.0 | PASS | **Conflicts** with paddlex's pinned `opencv-contrib-python==4.10.0.84` → docling and Paddle run in separate worker images (ADR-017) |
| pillow | 13.0.0 | MIT-CMU | PASS | MIT-family |
| sentence-transformers | 6.3.0 | Apache-2.0 | PASS | Loads BGE-M3 dense embeddings (preferred over FlagEmbedding) |
| FlagEmbedding | 1.4.2 | MIT (GitHub; PyPI field empty) | PASS | Only if sparse/multi-vector BGE-M3 outputs are needed; scanner whitelist entry required |
| pgvector (python) | 0.5.1 | MIT | PASS | |
| openai | 3.68.0 | Apache-2.0 | PASS | Only in `ai_gateway.adapters.openai` |
| google-genai | 3.9.0 | Apache-2.0 | PASS | Only in `ai_gateway.adapters.gemini`; production-disabled |
| ollama (python) | 0.6.5 | MIT | PASS | |
| sympy / pint | 1.14.0 / 0.26.2 | BSD-3 | PASS | Deterministic answer checkers with units |
| datasketch | 2.0.0 | MIT | PASS | MinHash/LSH |
| imagehash | 5.0.3 | BSD-2 | PASS | Diagram perceptual hash |
| structlog | 26.1.0 | MIT OR Apache-2.0 | PASS | |
| opentelemetry-sdk / -instrumentation-fastapi | 1.46.1 / 0.67b1 | Apache-2.0 | PASS | |
| opentelemetry-exporter-otlp-proto-http | 1.46.1 | Apache-2.0 | PASS (checked 15 Dec 2026, PyPI + OSV: no advisories) | Pulls opentelemetry-proto, -exporter-otlp-proto-common (Apache-2.0), protobuf 7.37.0 (BSD-3-Clause), googleapis-common-protos 1.76.0 (Apache-2.0), requests 2.34.2 (Apache-2.0), urllib3 (MIT), charset-normalizer (MIT), idna (BSD-3-Clause). Used only when an OTLP endpoint is configured |
| sentry-sdk | 3.1.0 | MIT | PASS | |
| prometheus-client | 0.26.0 | Apache-2.0 AND BSD-2 | PASS | |
| httpx / tenacity | 0.29.0 / 9.2.1 | BSD-3 / Apache-2.0 | PASS | |
| puremagic | 2.3.0 | MIT | PASS | Magic-byte detection (no libmagic) |
| aioclamd | 1.1.0 | MIT | PASS | ClamAV client; `clamd`/`pyclamd` are LGPL and abandoned — not used |
| nh3 | 0.3.8 | MIT | PASS (rechecked 16 Dec 2026: PyPI, GitHub LICENSE, OSV for nh3 and ammonia) | Installed in M2 to sanitise `TABLE_HTML` on write with a table-only allow-list. The 0.3.8 wheel bundles ammonia 4.2.5 (MIT/Apache-2.0), newer than every ammonia fix including RUSTSEC-2026-0533 (SVG/MathML mutation XSS, fixed in 4.2.5) and RUSTSEC-2026-0373 (CSS url, fixed in 4.2.4); our allow-list admits no SVG, MathML or style anyway. `bleach` is archived — NOT RECOMMENDED |
| uuid-utils | 1.3.0 | BSD-3 | PASS | UUIDv7 on Python 3.13 |
| aioboto3 / boto3 | — | Apache-2.0 | **To check in M1** | S3 client; not in the 14 Dec check |
| import-linter | — | BSD-2 (to verify) | **To check in M1** | Module boundary contracts |
| pytest / pytest-asyncio / testcontainers | 9.2.0 / 1.5.0 / 4.15.0 | MIT / Apache-2.0 / Apache-2.0 | PASS (dev) | |
| mypy / ruff | 2.4.1 / 0.17.7 | MIT | PASS (dev) | |
| locust | 2.48.0 | MIT | PASS (dev) | **Chosen load tool** (instead of k6) |
| pip-licenses | 6.0.2 | MIT | PASS (dev) | CI licence scan for Python; use a current patch release of Python |

## 4. Services and container images

| Component | Version | Licence | Verdict | Notes |
| --- | --- | --- | --- | --- |
| PostgreSQL | 18.7 | PostgreSQL | PASS | |
| pgvector | 1.0.0 | PostgreSQL | PASS | |
| Valkey | 9.2.2 | BSD-3 | PASS | |
| PgBouncer | 1.26.1 | ISC | PASS | No official image; build our own from source or pin `edoburu/pgbouncer:v1.26.1-p0` after review |
| **SeaweedFS** (local/integration S3) | 4.57 | Apache-2.0 | PASS | **Chosen local S3 emulator** (OSS edition only) |
| **Adobe S3Mock** (CI unit tests) | 5.2.3 | Apache-2.0 | PASS | |
| RustFS | 1.0.7 | Apache-2.0 | PASS | Alternative; young |
| ClamAV | 1.5.5 | GPL-2.0 | **NEEDS APPROVAL** | Separate, unmodified container over TCP via aioclamd; never linked |
| Tesseract OCR | 5.5.5 | Apache-2.0 | PASS | |
| LibreOffice | 26.8.3 | MPL-2.0 (core repo also carries GPL/LGPL files) | PASS as unmodified separate `soffice --headless` process | Legal note advisable |
| Ollama | 0.40.22 | MIT | PASS | Weights checked separately (§6) |
| Caddy (reverse proxy), image `caddy:2.11.9-alpine` | 2.11.9 (released 2026-11-05) | Apache-2.0 ([LICENSE](https://github.com/caddyserver/caddy/blob/master/LICENSE)) | PASS (checked 2026-12-15) | Official Docker image. OSV: no advisories affect 2.11.9 (35 historical, all fixed; latest GO-2026-6874 fixed in 2.11.9). Single Go binary, permissive Go deps. Alpine base contains BusyBox (GPL-2.0) as separate unmodified OS tools, as in every Alpine image. Pin by digest in staging/production |
| Base images: `python:3.13-slim`, `node:24-alpine`, `ghcr.io/astral-sh/uv:0.13.15` | — | PSF / MIT / MIT-Apache-2.0 (OS packages: Debian/Alpine mixes incl. GPL tools, unmodified) | PASS (checked 2026-12-15) | Docker Official Images and Astral's official uv image. Pin by digest before staging |
| ClamAV image `clamav/clamav:1.5.5` | 1.5.5 | GPL-2.0 | APPROVED by owner (Q3, 2026-12-14) | Separate unmodified container; reached over TCP via aioclamd |
| SeaweedFS image `chrislusf/seaweedfs:4.57` | 4.57 | Apache-2.0 | PASS | Local development S3 only |
| gitleaks (CI secret scan) | 8.30.1 (released 2026-03-21) | MIT | PASS (checked 2026-12-15, dev tool) | Downloaded by version in CI and checked against the release's SHA-256 (`GITLEAKS_SHA256` in ci.yml); not shipped. The gitleaks GitHub Action is not used (needs a licence key for organisations) |
| pip-audit (CI vulnerability scan) | 2.10.1 (released 2026-06-10) | Apache-2.0 (PyPI classifier) | PASS (checked 2026-12-15, dev tool) | PyPA project. Run in CI with `uvx --from pip-audit==2.10.1` against `uv export --no-dev` (hash-pinned), so it never enters `uv.lock` or the image. Its own deps (CacheControl, cyclonedx-python-lib, pip-api, pip-requirements-parser, requests, rich, platformdirs, tomli) are Apache-2.0/MIT. Local run 2026-12-15: no known vulnerabilities in the 485-line production export |
| pnpm audit (CI vulnerability scan) | built into pnpm 12.29.0 | MIT | PASS (no new dependency) | `pnpm audit --prod --audit-level high` in CI. Local run 2026-12-15: no known vulnerabilities |
| GitHub Actions: actions/checkout, setup-node, setup-python, upload-artifact | v7.0.1 / v7.2.0 / v7.1.0 / v7.0.2 | MIT | PASS (checked 2026-12-15) | First-party only, pinned by commit SHA in `.github/workflows/ci.yml` |
| js-yaml (transitive, via ESLint) | 4.3.3 | MIT | PASS (dev) | Used by `scripts/validate-compose.mjs`; not a direct dependency |
| Prometheus | 3.17.0 | Apache-2.0 | PASS | |
| OpenTelemetry Collector | — | Apache-2.0 (to verify) | **To check in M1** | |
| Sentry SaaS | — | Proprietary SaaS | PASS (service; DPA review) | |
| Grafana Cloud (Free/Pro) | — | SaaS terms | PASS (service) | Preferred over self-hosted Grafana |

## 5. Rejected or approval-gated (summary)

| Item | Verdict | Replacement |
| --- | --- | --- |
| PyMuPDF | REJECT (AGPL without Artifex licence) | pypdf + pypdfium2 |
| MinIO | REJECT (AGPL, archived) | SeaweedFS (dev), managed S3-compatible (prod) |
| Redis 8 server | REJECT (policy) | Valkey |
| LocalStack | NEEDS APPROVAL / not recommended (Community archived Mar 2026; free plan non-commercial) | SeaweedFS + S3Mock |
| Garage | NEEDS APPROVAL (AGPL) | SeaweedFS |
| Ceph RGW | NEEDS APPROVAL (LGPL), heavyweight | SeaweedFS |
| psycopg 3 | NEEDS APPROVAL (LGPL) | asyncpg |
| clamd / pyclamd | NEEDS APPROVAL (LGPL) + abandoned | aioclamd |
| bleach | NOT RECOMMENDED (archived) | nh3 |
| Grafana self-hosted | NEEDS APPROVAL (AGPL) | Grafana Cloud |
| Sentry self-hosted | NEEDS APPROVAL (FSL) | Sentry SaaS |
| k6 | NEEDS APPROVAL (AGPL; dev tool) | Locust (MIT) |
| Llama 3.3 / Llama 4 / Gemma 3 weights | NEEDS APPROVAL (custom licences + AUP) | Apache/MIT models in §6 |

**Approval requests for the owner** (needed before M1/M3 can use them): ClamAV container (GPL-2.0, separate service,
spec already plans this); python-bidi (LGPL, unavoidable with PaddleOCR); TableFormer weights (CDLA-Permissive-2.0
acknowledgement). See PROGRESS open questions Q3.

## 6. Model weights

| Model | Licence | Verdict | Use |
| --- | --- | --- | --- |
| BAAI/bge-m3 | MIT | PASS | Embeddings (1024-dim) |
| PP-OCRv5 server/mobile det + rec | Apache-2.0 | PASS | OCR (Latin) |
| devanagari_PP-OCRv5_mobile_rec | Apache-2.0 | PASS | OCR (Hindi). A server-size Devanagari v5 model was not checked |
| PP-FormulaNet S/L, PP-FormulaNet_plus S/M/L | Apache-2.0 | PASS | Formula → LaTeX |
| PP-DocLayout_plus-L, PP-DocLayout-L, PP-DocBlockLayout | Apache-2.0 | PASS | Layout (PP-StructureV3) |
| docling-project/docling-layout-heron | Apache-2.0 | PASS | Layout (Docling) |
| docling-project/docling-models (TableFormer) | CDLA-Permissive-2.0 and Apache-2.0 | PASS-equivalent, **owner acknowledgement** | Tables |
| Ollama: gpt-oss, qwen3 / qwen3-vl, mistral-small3.2, granite4, gemma4, olmo2 | Apache-2.0 | PASS | Local LLM candidates (accuracy to be measured on the regression set before use) |
| Ollama: phi4, deepseek-r1 (`latest` tag only) | MIT | PASS (per tag check) | Other size tags may derive from other bases — check each |
| Ollama: nomic-embed-text | Apache-2.0 | PASS | Optional embedding alternative |
| Ollama: llama3.3, llama4, gemma3 | Custom licences | NEEDS APPROVAL | Not used |

## 7. Transitive findings to keep in mind

1. docling's standard install is permissive throughout; its optional extras (`all`) were not exhaustively audited.
2. paddleocr → paddlex → python-bidi (LGPL); paddlex pins opencv-contrib 4.10 and numpy < 2.4.
3. docling-parse vendors FreeType (FTL requires an attribution notice) and other permissive C/C++ libraries.
4. certifi and tqdm (MPL-2.0) pass when unmodified; ujson (BSD-3 AND TCL) passes as BSD-style.
5. A lockfile-level licence scan in CI (M1) is the control that closes the gap between this top-level review and the
   full resolved tree.

## 8. Still to verify (carried into M1)

Serwist under Turbopack; openapi-typescript with TS 6; per-file licence split in docling-models; server-size Devanagari
OCR model; pgvector version on the chosen managed host; advisories for container images (add Trivy or Grype — licence-check
first); Docker Desktop vs Engine licence for the owner's machine; aioboto3, import-linter, Caddy, OTel Collector.

### 8.1 Tools named in other documents but not yet verified

These appear in TEST_STRATEGY, PERFORMANCE_BUDGET, SECURITY_MODEL or ADR-010. **None has been checked yet.** The
licence shown is what we expect to find, **not verified**; each gets a full `/licence-check` before it is added in M1+.

| Tool | Used for | Expected licence (unverified) | Note |
| --- | --- | --- | --- |
| hypothesis | Property-based tests (Python) | MPL-2.0 | Weak copyleft, dev only, unmodified — would PASS as dev tool |
| fake-indexeddb | IndexedDB in Vitest | Apache-2.0 | dev |
| server-only | Guard server modules in Next.js | MIT | |
| @next/bundle-analyzer | Bundle budget check | MIT | dev |
| @lhci/cli (Lighthouse CI) | Web-vitals lab checks | Apache-2.0 | dev |
| gitleaks | Secret scanning in CI | MIT | dev/CI |
| Semgrep CE | SAST rules | LGPL-2.1 (engine) | Would need owner approval as a dev tool; alternative: ruff `S` rules + bandit (Apache-2.0) + CodeQL if hosting on GitHub |
| Trivy / Grype | Container and dependency scanning | Apache-2.0 | CI |
| OWASP ZAP | Authenticated DAST (M8) | Apache-2.0 | Run as a separate container against staging |

