# Dependency verification: proprietary commercial web platform

**Date checked: 14 December 2026.** All versions, dates and licences below were read live from official sources on that date:

- **npm:** `registry.npmjs.org/<pkg>` (dist-tags, `time`, `license`, `engines`, `peerDependencies`).
- **PyPI:** `pypi.org/pypi/<pkg>/json` (version, first upload time of that version, `license_expression`/`license`/classifiers, `requires_dist`, wheel tags).
- **GitHub:** `gh api repos/...` (licence, archived flag, last push, releases, tags, LICENSE/COPYING/README contents).
- **Docker Hub:** the v2 tags API. Ceph images come from quay.io and Zenko images from ghcr.io.
- **Hugging Face:** `huggingface.co/api/models/<id>`.
- **Ollama:** `registry.ollama.ai` manifest licence layers.
- **Other official pages:** postgresql.org (versioning page and docs), devguide.python.org, python.org release API, docs.python.org, the nodejs/Release `schedule.json`, download.documentfoundation.org, localstack.cloud/pricing, grafana.com/pricing, serwist.pages.dev.
- **Advisories:** one OSV `querybatch` (api.osv.dev) against the exact latest version of 101 npm/PyPI packages. **It returned zero known advisories for every latest version checked.** That does not cover services, Docker images or C libraries.

"Released" means the publish/upload date of that exact version.

Verdict key:
- **PASS:** MIT, BSD, Apache-2.0, ISC, MPL-2.0 (unmodified), PostgreSQL, PSF, Unlicense, 0BSD, CC0.
- **NEEDS APPROVAL:** GPL, LGPL (in-process), AGPL, SSPL, RSAL, FSL, BUSL, custom or non-commercial licences, and weights with use restrictions.
- **REJECT:** no licence, abandoned with open critical advisories, PyMuPDF (no commercial licence), MinIO, Redis 8.
- **NOT RECOMMENDED:** the licence passes but the project is deprecated or abandoned, with no open advisory found.

---

## 1. JavaScript / npm

| Component | Version | Released | Licence | Source | Maintenance | Verdict | Notes |
|---|---|---|---|---|---|---|---|
| next | 16.5.1 | 2026-12-07 | MIT | registry.npmjs.org/next | Very active (canary 16.6.0-canary.18) | PASS | `engines.node >=20.9.0` (see Node section). Peer react `^18.2 \|\| ^19`. |
| react | 19.3.1 | 2026-10-14 | MIT | registry.npmjs.org/react | Active | PASS | |
| react-dom | 19.3.1 | 2026-10-14 | MIT | registry.npmjs.org/react-dom | Active | PASS | |
| typescript | 7.0.2 (`latest`) | 2026-07-08 | Apache-2.0 | registry.npmjs.org/typescript | Active (7.1 RC out) | PASS, but **pin 6.0.3** | **Compatibility trap:** `typescript-eslint@8.75.0` and `eslint-config-next@16.5.1` declare peer `typescript >=4.8.4 <6.1.0`, and `openapi-typescript@7.13.0` declares peer `typescript ^5.x`. Latest 6.x is 6.0.3 (2026-04-16). Use 6.0.3 until typescript-eslint supports 7. |
| tailwindcss | 4.3.5 | 2026-11-06 | MIT | registry.npmjs.org/tailwindcss | Active | PASS | |
| shadcn (CLI) | 4.24.1 | 2026-12-04 | MIT | registry.npmjs.org/shadcn | Active | PASS | Requires node >=20.18.1. Copies component source into the repo. |
| radix-ui | 1.8.4 | 2026-12-07 | MIT | registry.npmjs.org/radix-ui | Active | PASS | Supports React 19. |
| @radix-ui/react-dialog | 1.3.4 | 2026-12-07 | MIT | registry.npmjs.org/@radix-ui%2Freact-dialog | Active | PASS | |
| lucide-react | 1.91.0 | 2026-12-12 | ISC | registry.npmjs.org/lucide-react | Active | PASS | |
| @tanstack/react-query | 5.108.7 | 2026-12-08 | MIT | registry.npmjs.org | Active | PASS | |
| react-hook-form | 7.93.0 | 2026-12-05 | MIT | registry.npmjs.org | Active | PASS | |
| zod | 4.6.7 | 2026-10-12 | MIT | registry.npmjs.org/zod | Active | PASS | |
| @hookform/resolvers | 7.0.16 | 2026-12-13 | MIT | registry.npmjs.org | Active | PASS | Peer zod `^3.25 \|\| ^4`, react-hook-form `^7.55`. |
| recharts | 3.11.3 | 2026-11-29 | MIT | registry.npmjs.org/recharts | Active | PASS | Peer `react-is` required. |
| katex | 0.19.1 | 2026-10-23 | MIT | registry.npmjs.org/katex | Active | PASS | |
| motion | 15.0.2 | 2026-12-08 | MIT | registry.npmjs.org/motion | Active | PASS | Confirmed: `motion` and `framer-motion` (also 15.0.2, same day) are published from the same repo, `github.com/motiondivision/motion`. `motion` is the current package name. |
| serwist | 9.6.0 | 2026-11-25 | MIT | registry.npmjs.org/serwist; github.com/serwist/serwist | Maintained (last push 2026-11-24) | PASS | |
| @serwist/next | 9.6.0 | 2026-11-25 | MIT | registry.npmjs.org; serwist.pages.dev/docs/next/getting-started | Maintained | PASS (with build caveat) | Peer `next >=14.0.0`, so it installs on Next 16. The official getting-started guide is written for webpack. Next 16 defaults to Turbopack, so either build with webpack or use **@serwist/turbopack 9.6.0** (MIT, 2026-11-25, peer `next >=14`, needs esbuild). |
| idb | 8.0.4 | 2026-10-06 | ISC | registry.npmjs.org/idb | Active | PASS | |
| dexie | 4.4.7 | 2026-10-19 | Apache-2.0 | registry.npmjs.org/dexie | Active | PASS | |
| openapi-typescript | 7.13.0 | 2026-02-11 | MIT | registry.npmjs.org; github openapi-ts/openapi-typescript | Last release ~10 months ago; repo pushed 2026-11-29 | PASS | Peer `typescript ^5.x` produces a peer warning (or a strict-peer failure) with TS 6.x/7.x. Test it before adopting. |
| openapi-fetch | 0.17.0 | 2026-02-11 | MIT | registry.npmjs.org | Same repo as above | PASS | Pre-1.0. |
| vitest | 5.1.2 | 2026-11-25 | MIT | registry.npmjs.org/vitest | Active | PASS | `engines.node ^22.12.0 \|\| ^24.0.0 \|\| >=26.0.0`. |
| @testing-library/react | 16.3.3 | 2026-08-27 | MIT | registry.npmjs.org | Active | PASS | Peer `@testing-library/dom ^10`. |
| @playwright/test | 1.66.0 | 2026-12-10 | Apache-2.0 | registry.npmjs.org | Active | PASS | node >=20. |
| @axe-core/playwright | 4.14.1 | 2026-11-24 | MPL-2.0 | registry.npmjs.org | Active | PASS (unmodified) | node >=22.12.0. Dev tool. |
| axe-core | 4.14.1 | 2026-11-16 | MPL-2.0 | registry.npmjs.org/axe-core | Active | PASS (unmodified) | Do not modify its source files. |
| eslint | 10.17.0 | 2026-12-11 | MIT | registry.npmjs.org/eslint | Active | PASS | node `^20.19 \|\| ^22.13 \|\| >=24`. |
| prettier | 3.10.3 | 2026-12-14 | MIT | registry.npmjs.org/prettier | Active | PASS | |
| next-intl | 4.17.3 | 2026-12-14 | MIT | registry.npmjs.org/next-intl | Active | PASS | Peer `next ^16.0.0` included. en/hi is a locale configuration matter; no extra package needed. |
| license-checker-rseidelsohn | 5.0.1 | 2026-05-27 | BSD-3-Clause | registry.npmjs.org; GitHub RSeidelsohn/... (pushed 2026-12-03) | Maintained | PASS | Requires **node >=24, npm >=11**. Alternative: `@onebeyond/license-checker` 2.2.0 (MIT, 2026-01-22). The original `license-checker` 25.0.1 (2019) is unmaintained; do not use it. |
| pnpm | 12.29.0 | 2026-12-10 | MIT | registry.npmjs.org/pnpm (`latest` tag) | Active | PASS | node >=18. |
| typescript-eslint (supporting) | 8.75.0 | 2026-12-07 | MIT | registry.npmjs.org | Active | PASS | Source of the TS `<6.1.0` constraint. |
| eslint-config-next (supporting) | 16.5.1 | 2026-12-07 | MIT | registry.npmjs.org | Active | PASS | Same TS `<6.1.0` constraint. |

### Node.js minimum for Next.js 16

- `next@16.5.1` `engines.node` is **`>=20.9.0`**.
- **Node 20 reached end of life on 2026-04-30** (nodejs/Release `schedule.json`), so the stated minimum is EOL.
- Node 22 is in maintenance until 2027-04-30.
- **Node 24** is in maintenance LTS since 2026-10-20, with EOL 2028-04-30.
- **Node 26** is active LTS since 2026-10-28, with EOL 2029-04-30.
- Toolchain floors: vitest 5 needs `^22.12 || ^24 || >=26`, @axe-core/playwright needs >=22.12, and license-checker-rseidelsohn 5 needs >=24.
- **Recommendation: Node 24 LTS or Node 26 LTS.** Current patches are 24.24.0 and 26.15.0, both released 2026-12-09.

---

## 2. Python / PyPI

Python release status (devguide.python.org/versions; python.org release API):

| Branch | Latest | Released | Status | EOL |
|---|---|---|---|---|
| 3.12 | 3.12.16 | 2026-10-25 | security-only | 2028-10 |
| 3.13 | 3.13.18 | 2026-10-25 | **security-only** | 2029-10 |
| 3.14 | 3.14.11 | 2026-12-08 | bugfix | 2030-10 |
| 3.15 | 3.15.3 | 2026-12-08 | bugfix (first release 2026-10-09) | 2031-10 |

Interpreter support of key packages, from `requires_python` and wheel tags:

- **FastAPI 0.168.0:** `>=3.11`, pure-Python wheel.
- **Pydantic 2.14.4:** `>=3.10`.
- **docling 2.159.0:** `>=3.10,<4.0`. Its compiled dependency docling-parse ships wheels for cp310 to **cp315**.
- **torch 2.15.0:** cp311 to cp315.
- **paddlepaddle:** PyPI's latest is **3.3.1** (2026-03-24), with wheels for **cp39 to cp313 only**. Paddle's own index (paddlepaddle.org.cn/packages/stable/cpu/) carries **3.4.0**, matching the GitHub release v3.4.0 of 2026-09-11, also **cp310 to cp313 only**.
- **No paddlepaddle wheel exists for Python 3.14 or 3.15.** Any process that imports paddle must run on Python 3.13, which is now security-only.
- Floors from other packages: numpy 2.5.5, scipy 1.18.1, pint 0.26.2 and puremagic 2.3.0 require >=3.12.

`uuid.uuid7()` is in the stdlib from **Python 3.14** ("Added in version 3.14", docs.python.org/3.14/library/uuid.html). It is not in 3.13, so use `uuid-utils` there.

| Component | Version | Released | Licence | Source | Maintenance | Verdict | Notes |
|---|---|---|---|---|---|---|---|
| fastapi | 0.168.0 | 2026-12-11 | MIT | pypi.org/pypi/fastapi/json | Active | PASS | py >=3.11 |
| pydantic | 2.14.4 | 2026-11-19 | MIT | PyPI | Active | PASS | |
| pydantic-settings | 2.16.4 | 2026-12-03 | MIT | PyPI | Active | PASS | |
| sqlalchemy | 2.1.10 | 2026-12-04 | MIT | PyPI | Active | PASS | |
| alembic | 1.20.1 | 2026-10-22 | MIT | PyPI | Active | PASS | |
| uvicorn | 0.57.0 | 2026-12-14 | BSD-3-Clause | PyPI | Active | PASS | |
| asyncpg | 0.32.0 | 2026-10-06 | Apache-2.0 | PyPI | Active | PASS | Preferred PG driver, since it avoids the LGPL issue below. |
| psycopg (v3) | 3.3.10 | 2026-12-08 | **LGPL-3.0-only** | PyPI (`license_expression`) | Active | **NEEDS APPROVAL** | LGPL library loaded in-process. `psycopg-binary` is also LGPL-3.0-only. LGPL use via dynamic import, unmodified, is usually acceptable but still needs owner approval. Use asyncpg to avoid it. |
| celery | 5.7.0 | 2026-11-05 | BSD-3-Clause | PyPI | Active | PASS | |
| valkey (valkey-py) | 6.2.0 | 2026-10-12 | MIT | PyPI; github valkey-io/valkey-py (pushed 2026-12-08) | Active | PASS | Recommended client. |
| redis (redis-py client) | 8.2.0 | 2026-11-23 | MIT | PyPI; github redis/redis-py (MIT) | Active | PASS (client only) | The **client** is MIT. The Redis 8 **server** is REJECT by policy (section 3). |
| argon2-cffi | 25.1.0 | 2025-06-03 | MIT | PyPI | Last release 18 months ago | PASS | Repo activity not checked. |
| pyotp | 2.12.5 | 2026-12-10 | MIT | PyPI | Active | PASS | |
| pyjwt | 2.15.1 | 2026-09-28 | MIT | PyPI | Active | PASS | |
| joserfc | 1.8.0 | 2026-11-03 | BSD-3-Clause | PyPI | Active | PASS | Either this or pyjwt. |
| pypdf | 7.3.1 | 2026-12-08 | BSD-3-Clause | PyPI | Active | PASS | |
| pypdfium2 | 5.15.2 | 2026-11-09 | BSD-3-Clause, Apache-2.0 (+ bundled PDFium dependency licences) | PyPI | Active | PASS | Permissive replacement for PyMuPDF. |
| docling | 2.159.0 | 2026-12-14 | MIT | PyPI; github docling-project/docling | Very active | PASS | Now a thin meta-package over `docling-slim[standard]`. See transitive section. |
| docling-parse | 7.29.1 | 2026-12-11 | MIT | PyPI; GitHub LICENSE MIT | Active | PASS | Vendors permissively licensed C/C++ libraries (see transitive section). |
| docling-core / docling-ibm-models | 2.110.0 / 4.0.5 | 2026-12-07 / 2026-11-25 | MIT / MIT | PyPI | Active | PASS | |
| paddleocr | 3.8.0 | 2026-12-03 | Apache-2.0 | PyPI; github PaddlePaddle/PaddleOCR (Apache-2.0) | Active | PASS (transitive flag) | Always pulls `paddlex[ocr-core]`, which pulls **python-bidi (LGPL)**. See transitive section. |
| paddlex | 3.8.0 | 2026-12-02 | Apache-2.0 | PyPI | Active | PASS (transitive flag) | Pins `opencv-contrib-python==4.10.0.84` and `numpy<2.4`. Depends on `modelscope` and `aistudio-sdk` (both Apache-2.0). |
| paddlepaddle | 3.3.1 (PyPI) / 3.4.0 (Paddle index) | 2026-03-24 / GitHub v3.4.0 2026-09-11 | Apache-2.0 | PyPI; paddlepaddle.org.cn index; GitHub releases | Active | PASS | **No wheels for Python 3.14/3.15.** |
| pytesseract | 0.3.13 | 2024-08-16 | Apache-2.0 | PyPI; GitHub madmaze/pytesseract (pushed 2026-12-07) | No release in over 2 years, repo still active | PASS | Thin subprocess wrapper. `tesserocr` 2.13.0 (MIT, 2026-11-12) is an actively released alternative. |
| python-docx | 1.2.0 | 2025-06-16 | MIT | PyPI | Slow cadence | PASS | |
| openpyxl | 3.1.5 | 2024-06-28 | MIT | PyPI | No release in about 2.5 years | PASS | Watch maintenance. |
| pandas | 3.1.2 | 2026-11-30 | BSD-3-Clause | PyPI | Active | PASS | py >=3.11 |
| opencv-python-headless | 5.1.0.95 | 2026-11-17 | Apache-2.0 | PyPI | Active | PASS | **Conflict risk:** paddlex installs `opencv-contrib-python==4.10.0.84` alongside it, and both provide the `cv2` module. Keep docling and paddle in separate environments or images. |
| pillow | 13.0.0 | 2026-10-16 | MIT-CMU | PyPI | Active | PASS | MIT-CMU is a permissive HPND/MIT variant. It is not literally on the allow-list; treat it as MIT-family. |
| FlagEmbedding | 1.4.2 | 2026-08-24 | MIT (GitHub LICENSE) | PyPI (no licence metadata); github FlagOpen/FlagEmbedding | Active (pushed 2026-10-27) | PASS | PyPI metadata has an **empty licence field**, so scanners report "UNKNOWN". Record MIT from GitHub manually. Pulls torch, transformers, datasets, peft and ir-datasets (all Apache/MIT). |
| sentence-transformers | 6.3.0 | 2026-11-11 | Apache-2.0 | PyPI | Active | PASS | Can load bge-m3 dense embeddings without FlagEmbedding. |
| pgvector (python) | 0.5.1 | 2026-10-09 | MIT | PyPI; github pgvector/pgvector-python | Active | PASS | |
| openai | 3.68.0 | 2026-12-12 | Apache-2.0 | PyPI | Active | PASS | |
| google-genai | 3.9.0 | 2026-12-10 | Apache-2.0 | PyPI | Active | PASS | |
| ollama (python) | 0.6.5 | 2026-12-03 | MIT | PyPI | Active | PASS | |
| sympy | 1.14.0 | 2025-04-27 | BSD (BSD-3-Clause) | PyPI | Slow cadence | PASS | |
| pint | 0.26.2 | 2026-10-19 | BSD-3-Clause | PyPI | Active | PASS | py >=3.12 |
| datasketch | 2.0.0 | 2026-07-05 | MIT | PyPI | Active | PASS | |
| imagehash | 5.0.3 | 2026-12-13 | BSD-2-Clause | PyPI | Active | PASS | |
| structlog | 26.1.0 | 2026-06-06 | MIT OR Apache-2.0 | PyPI | Active | PASS | |
| opentelemetry-sdk | 1.46.1 | 2026-12-04 | Apache-2.0 | PyPI | Active | PASS | |
| opentelemetry-instrumentation-fastapi | 0.67b1 | 2026-12-04 | Apache-2.0 | PyPI | Active (beta versioning) | PASS | |
| sentry-sdk | 3.1.0 | 2026-12-10 | MIT | PyPI; github getsentry/sentry-python (MIT) | Active | PASS | |
| prometheus-client | 0.26.0 | 2026-07-24 | Apache-2.0 AND BSD-2-Clause | PyPI | Active | PASS | |
| httpx | 0.29.0 | 2026-11-26 | BSD-3-Clause | PyPI | Active | PASS | |
| tenacity | 9.2.1 | 2026-10-07 | Apache-2.0 | PyPI | Active | PASS | |
| pytest | 9.2.0 | 2026-10-27 | MIT | PyPI | Active | PASS | |
| pytest-asyncio | 1.5.0 | 2026-11-12 | Apache-2.0 | PyPI | Active | PASS | |
| testcontainers | 4.15.0 | 2026-07-24 | Apache-2.0 | PyPI | Active | PASS | |
| mypy | 2.4.1 | 2026-10-28 | MIT | PyPI | Active | PASS | |
| ruff | 0.17.7 | 2026-12-10 | MIT | PyPI | Active | PASS | |
| locust | 2.48.0 | 2026-12-02 | MIT | PyPI; github locustio/locust | Active | PASS | |
| pip-licenses | 6.0.2 | 2026-12-12 | MIT | PyPI; github raimon49/pip-licenses | Active | PASS | Its `requires_python` excludes many patch releases (e.g. 3.13.0, 3.14.0). Use a current patch release. |
| uv | 0.13.15 | 2026-12-12 | MIT OR Apache-2.0 | PyPI | Very active | PASS | |
| python-magic | 0.4.27 | 2022-06-07 | MIT (GitHub LICENSE) | PyPI; github ahupp/python-magic (pushed 2026-12-12) | No PyPI release in 4.5 years | PASS (stale) | Needs system **libmagic** from `file`. Its COPYING is a BSD-2-Clause-style licence (latest tag FILE5_48, 2026-06-07), which passes. |
| puremagic | 2.3.0 | 2026-11-16 | MIT | PyPI; github cdgriffith/puremagic | Active | PASS (preferred) | Pure Python, no libmagic needed. py >=3.12. |
| clamd | 1.0.2 | 2014-08-21 | LGPL (classifier); GitHub repo has **no licence file** | PyPI; github graingert/python-clamd | **Abandoned** (no release since 2014) | **NEEDS APPROVAL; not recommended** | LGPL and abandoned. OSV shows no advisories. |
| pyclamd | 0.4.0 | 2017-08-27 | LGPL-3.0-or-later | PyPI | **Abandoned** | **NEEDS APPROVAL; not recommended** | |
| aioclamd | 1.1.0 | 2026-09-17 | MIT | PyPI (repo github hbldh/aioclamd) | Active | PASS (recommended clamd client) | `clamav-client` 0.7.2 is GPL-2.0, which would be NEEDS APPROVAL. |
| bleach | 6.4.0 | 2026-06-05 | Apache-2.0 | PyPI ("Development Status :: 7 - Inactive"); github mozilla/bleach **archived** | Deprecated/archived | NOT RECOMMENDED | No open OSV advisory on 6.4.0, so not REJECT. Use nh3. |
| nh3 | 0.3.8 | 2026-11-17 | MIT | PyPI; github messense/nh3 | Active | PASS (recommended) | |
| uuid-utils | 1.3.0 | 2026-11-27 | BSD-3-Clause | PyPI | Active | PASS | Only needed on Python 3.13 or older. |
| PyMuPDF (reference) | (PyPI shows `2.2`, 2026-11-25) | 2026-11-25 | AGPL-3.0 or Artifex commercial | PyPI | Active | **REJECT** (policy) | **Not** found in the docling or paddleocr dependency metadata checked. |

---

## 3. Services / images

| Component | Version | Released | Licence | Source | Maintenance | Verdict | Notes |
|---|---|---|---|---|---|---|---|
| PostgreSQL 17 | 17.12 | Docker image updated 2026-12-10 | PostgreSQL | postgresql.org/support/versioning; hub.docker.com `postgres` | Supported until 2029-11-08 | PASS | **No `uuidv7()`**: the PG 17 functions-uuid docs page has zero matches. |
| PostgreSQL 18 | 18.7 | Image updated 2026-12-10 (18.0 was 2025-09-25) | PostgreSQL | same | Supported until 2030-11-14 | PASS (**recommended**) | **Native `uuidv7([shift interval])`** confirmed in the PG 18 docs. |
| PostgreSQL 19 | 19.0 | 2026-11-19 | PostgreSQL | same | Supported until 2031-11-19 | PASS | Only one month old. Wait for 19.1+ before production. |
| pgvector | 1.0.0 | 2026-12-08 | PostgreSQL | github pgvector/pgvector (LICENSE, CHANGELOG); hub.docker.com `pgvector/pgvector` | Active | PASS | Supports PG 15+. Images: `pgvector/pgvector:1.0.0-pg18` (also `-pg18-trixie`, `-pg18-bookworm`, `pg17`, `pg19`). **1.0.0 changes defaults** (HNSW iterative scans on by default; IVFFlat default probes = sqrt(lists)). Read the upgrade notes. Previous release: 0.8.7 (2026-10-01). |
| Valkey | 9.2.2 | 2026-12-09 | BSD-3-Clause | github valkey-io/valkey; hub.docker.com `valkey/valkey:9.2.2` | Very active (8.x and 7.2 lines also patched 2026-12-09) | PASS | |
| Redis 8 server | 8.8.6 / 8.6.10 tags exist | image 2026-12-11 | Not checked (policy-rejected) | hub.docker.com `redis` | Active | **REJECT** (policy) | Use Valkey. |
| PgBouncer | 1.26.1 | 2026-10-14 | ISC | github pgbouncer/pgbouncer (`COPYRIGHT`) | Active | PASS | No official Docker Hub image. Third-party `edoburu/pgbouncer:v1.26.1-p0` (2026-10-19); the bitnami tag list came back empty. |
| ClamAV | 1.5.5 (LTS line 1.4.7) | 2026-11-18 | **GPL-2.0** | github Cisco-Talos/clamav; hub.docker.com `clamav/clamav:1.5.5` (official, updated 2026-12-14) | Active | **NEEDS APPROVAL** | Acceptable as a separate, unmodified clamd container reached over TCP/socket via aioclamd. Do not link libclamav. |
| Tesseract OCR | 5.5.5 | 2026-11-26 | Apache-2.0 | github tesseract-ocr/tesseract | Active | PASS | |
| LibreOffice | 26.8.3 (also 26.2.7 on 2026-10-28) | 2026-11-11 | MPL-2.0 (`COPYING.MPL` in core repo) | download.documentfoundation.org/libreoffice/stable; github LibreOffice/core | Active | PASS (unmodified, separate headless process) | GitHub's licence detector reports GPL-3.0 for the core repo because it also has a GPL COPYING file. Run it only as an unmodified external `soffice --headless` process; a legal note is advisable. |
| Ollama | 0.40.22 | 2026-12-05 | MIT | github ollama/ollama; hub.docker.com `ollama/ollama:0.40.22` | Very active | PASS | Model weights are licensed separately (section 6). |
| MinIO | — | archived (last push 2026-04-24) | AGPL-3.0 | github minio/minio (**archived**) | Ceased development (also stated in the SeaweedFS README) | **REJECT** (policy) | |

---

## 4. Local S3 emulator candidates

| Component | Version | Released | Licence | Source | Maintenance | Verdict | Notes |
|---|---|---|---|---|---|---|---|
| SeaweedFS | 4.57 | 2026-12-07 | Apache-2.0 | github seaweedfs/seaweedfs; hub.docker.com `chrislusf/seaweedfs:4.57` | Very active (weekly releases) | PASS | Mature, persistent, real S3 gateway. A separate "SeaweedFS Enterprise" exists; use only the OSS edition. |
| Adobe S3Mock | 5.2.3 | 2026-09-19 | Apache-2.0 | github adobe/S3Mock; hub.docker.com `adobe/s3mock:5.2.3` | Active (pushed 2026-12-03) | PASS | A test mock, ideal for testcontainers/CI. Not intended as a dev store. |
| RustFS | 1.0.7 (1.1.0-preview.1 on 2026-12-13) | 2026-11-26 | Apache-2.0 | github rustfs/rustfs; hub.docker.com `rustfs/rustfs:1.0.7` | Very active; 1.0.x line is young (first entries seen Oct 2026) | PASS | MinIO-compatible reimplementation. README says "No Telemetry". Less battle-tested. |
| LocalStack | Unified image `2026.11.3` (2026-12-09); old OSS repo last tag v4.14.0 (2026-02-26) | — | OSS repo licence unclear (GitHub "NOASSERTION"); unified image under LocalStack commercial terms | github localstack/localstack (**archived** 2026-03-23); localstack.cloud/pricing | Community edition discontinued | **NEEDS APPROVAL** (paid) / not recommended | **Changed in 2026:** the Community edition was folded into a single image that needs an **auth token**. The free **Hobby plan is "for hobbyists & other non-commercial usage"**, and its terms "prohibit use for commercial purposes". Commercial use needs Base ($39/licence/month, annual) or higher. |
| Garage | 2.6.0 (3.0.0-beta1 tagged) | 2026-11-24 | **AGPL-3.0** | github deuxfleurs-org/garage (mirror) LICENSE; hub.docker.com `dxflrs/garage:v2.6.0` | Active | **NEEDS APPROVAL** | |
| Zenko CloudServer | 9.7.0 | 2026-12-14 | Apache-2.0 | github scality/cloudserver | Active releases | PASS (image caveat) | Docker Hub `zenko/cloudserver` tags are **stale since 2022/2023**. `ghcr.io/scality/cloudserver` exists, but a 9.7.0 image tag was not confirmed. |
| Ceph RGW | Latest stable image v21.2.0 (quay.io `ceph/ceph`, 2026-10-28); git tag v22.0.0 is dev | 2026-10-28 | **LGPL-2.1 or LGPL-3** (COPYING) | github ceph/ceph; quay.io/ceph/ceph | Active | NEEDS APPROVAL (LGPL; separate service) | Heavyweight; overkill for local dev. |

---

## 5. Observability / test tools

| Component | Version | Released | Licence | Source | Maintenance | Verdict | Notes |
|---|---|---|---|---|---|---|---|
| Grafana (self-hosted) | 13.4.0 | 2026-12-08 | **AGPL-3.0** | github grafana/grafana | Very active | **NEEDS APPROVAL** | Acceptable as a separate, unmodified container. |
| Grafana Cloud free tier | — | — | SaaS terms | grafana.com/pricing | Exists | PASS (SaaS terms review) | The Free tier ($0) exists alongside Pro (from $19/month + usage) and Enterprise. The page summary gives 14-day metrics retention; other limits were not extracted. |
| Prometheus | 3.17.0 | 2026-12-11 | Apache-2.0 | github prometheus/prometheus; `prom/prometheus:v3.17.0` | Very active | PASS | |
| k6 | 2.4.0 (v1 line 1.8.3) | 2026-11-12 | **AGPL-3.0** | github grafana/k6; `grafana/k6:2.4.0` | Active | **NEEDS APPROVAL** (dev tool only) | Or use Locust (MIT). |
| Locust | 2.48.0 | 2026-12-02 | MIT | PyPI; GitHub | Active | PASS | |
| Sentry SaaS | — | — | Proprietary SaaS | sentry.io | — | PASS (as a service, subject to a DPA/terms review) | |
| Sentry self-hosted server | — | — | **FSL-1.1-Apache-2.0** (getsentry/sentry LICENSE.md) | github getsentry/sentry | Active | **NEEDS APPROVAL** | Only relevant if self-hosting. |
| sentry-sdk | 3.1.0 | 2026-12-10 | MIT | PyPI | Active | PASS | |

---

## 6. Model weights

| Model | Licence | Source | Last modified | Verdict | Notes |
|---|---|---|---|---|---|
| BAAI/bge-m3 | MIT | huggingface.co/api/models/BAAI/bge-m3 | 2024-07-03 | PASS | Also on Ollama as `bge-m3` (MIT licence layer). |
| PaddlePaddle/PP-OCRv5_server_det, _server_rec, _mobile_det, _mobile_rec | Apache-2.0 | HF API | 2025-07-22 | PASS | |
| PaddlePaddle/devanagari_PP-OCRv5_mobile_rec | Apache-2.0 | HF API | 2025-10-16 | PASS | Hindi/Devanagari recognition. A server-size Devanagari v5 model was not found or checked. `devanagari_PP-OCRv3_mobile_rec` is also Apache-2.0. |
| PP-FormulaNet-S, -L, PP-FormulaNet_plus-S/-M/-L | Apache-2.0 | HF API | 2025-07-22 | PASS | |
| PP-StructureV3 layout: PP-DocLayout_plus-L, PP-DocLayout-L, PP-DocBlockLayout | Apache-2.0 | HF API | 2025-07-22 | PASS | `PaddlePaddle/PP-StructureV3` is a pipeline with no single HF repo (the API returned no model). |
| PaddlePaddle/PaddleOCR-VL (bonus) | Apache-2.0 | HF API | 2026-12-08 | PASS | |
| docling-project/docling-layout-heron | Apache-2.0 | HF API | 2026-02-09 | PASS | The old `ds4sd/...` id did not resolve via the API; the project moved to `docling-project`. `docling-layout-egret-large` is also Apache-2.0. |
| docling-project/docling-models (TableFormer + legacy layout) | **CDLA-Permissive-2.0 and Apache-2.0** (both tags) | HF API | 2025-12-03 | PASS-equivalent; **owner acknowledgement** | CDLA-Permissive-2.0 is permissive with no use restrictions, but it is not on the literal allow-list. Which files carry which licence was not determined. |
| ibm-granite/granite-docling-258M (optional VLM) | Apache-2.0 | HF API | 2026-11-30 | PASS | |

**Ollama models** (licence layer read from `registry.ollama.ai` manifests for the `latest` tag, cross-checked on Hugging Face where noted).

Recommended commercial-friendly models (PASS):
1. **gpt-oss**: Apache-2.0 (also on HF `openai/gpt-oss-20b` and `-120b`).
2. **qwen3 / qwen3.5 / qwen3-vl**: Apache-2.0 (HF `Qwen/Qwen3-8B`).
3. **mistral-small3.2**: Apache-2.0 (HF `mistralai/Mistral-Small-3.2-24B-Instruct-2506`).

Also PASS:
- **granite4:** Apache-2.0.
- **phi4:** MIT.
- **deepseek-r1:** MIT (latest tag; see "Could not verify" for size tags).
- **olmo2:** Apache-2.0.
- **nomic-embed-text:** Apache-2.0.
- **gemma4:** **Apache-2.0** (HF `google/gemma-4-*` repos tagged `license:apache-2.0`, created March to June 2026). This is a change from earlier Gemma terms.

NEEDS APPROVAL:
- **llama3.3:** Llama 3.3 Community Licence plus Acceptable Use Policy.
- **llama4:** Llama 4 Community Licence plus AUP.
- **gemma3:** Gemma Terms of Use.

---

## 7. Transitive and model-weight findings

1. **docling has no PyMuPDF or GPL/AGPL PDF engine.**
   - `docling` 2.159.0 requires only `docling-slim[standard]==2.159.0`.
   - The `standard` extra pulls `docling-parse` (MIT), `pypdfium2` (BSD-3/Apache-2.0), `docling-ibm-models` (MIT), `docling-core[chunking]` (MIT), `rapidocr` (Apache-2.0, without its `rtl` extra), torch, torchvision, transformers, accelerate, huggingface-hub, beautifulsoup4, marko, openpyxl, python-docx, python-pptx, mail-parser (Apache-2.0), python-oxmsg (MIT), polyfactory (MIT), pylatexenc (MIT), defusedxml (PSF), rtree (MIT), scipy (BSD), typer, rich, websockets and python-dotenv. All are permissive.
   - The `all` and optional extras add easyocr (Apache-2.0, last release 2024-09), tesserocr (MIT), playwright, openai-whisper, onnxruntime (MIT) and others. These were **not exhaustively audited**.
2. **docling does pull docling-parse, which is MIT.** It vendors these C/C++ libraries (from `cmake/extlib_*.cmake`):
   - qpdf v10/11/12: Apache-2.0.
   - FreeType: FTL or GPL-2.0 dual licence. FTL is permissive but requires an **attribution notice** in docs or about pages.
   - libjpeg (IJG), lcms2 (MIT), openjpeg (BSD-2), blend2d (Zlib), PDFium jbig2 (BSD/Apache), pybind11 (BSD-3), nlohmann json (MIT), cxxopts (MIT), loguru, utf8.
   - None are AGPL. Bundled-library licences were identified by library name, not by reading each vendored LICENSE file.
3. **paddleocr does not pull PyMuPDF.**
   - `paddleocr` → `paddlex[ocr-core]` → imagesize, `opencv-contrib-python==4.10.0.84`, pyclipper, **pypdfium2**, **python-bidi**, shapely.
   - **Trap: python-bidi 0.6.12 is LGPL** (PyPI classifier "GNU Library or Lesser General Public License"). It is an in-process compiled extension, so it is **NEEDS APPROVAL** even though paddleocr itself is Apache-2.0. It is always installed with the base `paddleocr` package.
   - Other paddlex core deps are permissive:
     - chardet 7.7.0: 0BSD. It was historically LGPL; this version is 0BSD.
     - modelscope and aistudio-sdk: Apache-2.0.
     - ujson: BSD-3-Clause AND TCL. TCL is a permissive BSD-style licence but not on the allow-list; note it.
     - prettytable, colorlog, ruamel.yaml, py-cpuinfo: BSD or MIT.
     - premailer: PSF (last release 2021).
   - The `ie`/`base` extras pull langchain etc.; avoid them unless needed.
4. **OpenCV conflict.** paddlex pins `opencv-contrib-python==4.10.0.84`, while rapidocr (docling) pulls `opencv-python-headless` (resolves to 5.1.0.95). Both install `cv2`. **Run docling and Paddle OCR in separate worker images.** That is also needed because Paddle requires Python ≤3.13.
5. **psycopg 3 is LGPL-3.0-only.** asyncpg (Apache-2.0) avoids this.
6. **python-magic → libmagic.** libmagic (`file`) uses a BSD-2-Clause-style licence, which passes. Do not install the PyPI package named `libmagic` (GPL v3, 2012); it is unrelated.
7. **certifi (MPL-2.0) and tqdm (MPL-2.0 AND MIT)** are common transitive dependencies. They pass if unmodified.
8. **FlagEmbedding has an empty licence field on PyPI.** Licence scanners will report it as UNKNOWN; whitelist it manually as MIT from GitHub.
9. **Model weights.** Every PaddleOCR, PP-FormulaNet, PP-DocLayout, bge-m3 and docling-layout-heron weight checked is Apache-2.0 or MIT with no use restrictions. The docling TableFormer repo adds CDLA-Permissive-2.0. Llama and Gemma 3 models have restrictive terms; Gemma 4 is Apache-2.0.

---

## 8. S3 emulator recommendation

**Use SeaweedFS (Apache-2.0, 4.57, 2026-12-07, `chrislusf/seaweedfs:4.57`) as the local and integration S3 store, and Adobe S3Mock (Apache-2.0, 5.2.3) for fast unit/CI tests.** Both PASS and are actively maintained.

- SeaweedFS is mature and persistent, with a full S3 gateway and frequent releases.
- RustFS (Apache-2.0, 1.0.7) is a credible MinIO-compatible alternative, but its 1.0 line is only weeks to months old.
- Avoid the following:
  - MinIO: REJECT, archived.
  - LocalStack: Community edition archived, and the free Hobby plan is non-commercial only.
  - Garage: AGPL-3.0.
  - Ceph RGW: LGPL and heavyweight.
  - Zenko CloudServer: licence is fine, but its Docker Hub images are stale.
- Write all app code against the generic S3 API (boto3/aioboto3 or the AWS SDK) so the emulator can be swapped.

---

## 9. Could not verify

- PostgreSQL 17.12 and 18.7 minor-release dates. Only Docker image update dates (2026-12-10) and major-version first-release dates were confirmed.
- Grafana Cloud free-tier quotas beyond "Free $0" with 14-day metrics retention (page summary only).
- Whether `@serwist/next` 9.6.0 works under Turbopack in Next 16. The official docs present it as the webpack integration; `@serwist/turbopack` exists but was not tested.
- Whether `openapi-typescript` 7.13.0 actually works with TypeScript 6/7 (only the peer range `^5.x` was read).
- Exact per-file licence split in `docling-project/docling-models` (CDLA-Permissive-2.0 vs Apache-2.0).
- A server-size Devanagari PP-OCRv5 recognition model: not looked up.
- The deepseek-r1 licence for non-`latest` Ollama tags. Only `latest` was checked. Some distilled sizes may derive from Llama or Qwen bases; check each tag before use.
- Any separate gpt-oss usage policy beyond the Apache-2.0 licence layer.
- A full resolved dependency tree (lockfile-level) for docling[all] and paddleocr[all]. Only `requires_dist` was inspected (top level plus key second level). Run `pip-licenses` or `uv pip compile` plus a licence scan in CI to confirm.
- Advisories for services and images (Valkey, ClamAV, Postgres, LibreOffice, SeaweedFS, etc.). OSV was queried only for npm/PyPI packages.
- argon2-cffi repository activity (latest PyPI release 2025-06-03).
- Whether a `9.7.0` tag of `ghcr.io/scality/cloudserver` exists (tag list was paginated and truncated).
- Redis 8 server licence text. Not checked, because the policy rejects it regardless.
