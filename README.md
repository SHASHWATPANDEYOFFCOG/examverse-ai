# ExamVerse AI

**Previous-year questions, server-timed mock tests and honest analytics for Indian competitive exams.**

[![CI](https://github.com/SHASHWATPANDEYOFFCOG/examverse-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/SHASHWATPANDEYOFFCOG/examverse-ai/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/Python-3.13-17365D)
![FastAPI](https://img.shields.io/badge/FastAPI-0.168-17365D)
![Next.js 16](https://img.shields.io/badge/Next.js-16-17365D)
![PostgreSQL 18](https://img.shields.io/badge/PostgreSQL-18-17365D)
[![License: MIT](https://img.shields.io/badge/License-MIT-D99A36)](LICENSE)

ExamVerse AI is a question bank built around verified sources. Repeated questions across years are detected
automatically and confirmed by reviewers, and mock tests are timed by the server. Students can also upload their
own papers to find which questions were asked before. Analytics always say how complete their data is.

![Home page with the paper explorer](docs/images/home.png)

## Highlights

- **Rights before content.** A question is public only while its source has a verified, unexpired right to
  publish. Withdrawing a source or upholding a copyright complaint removes its questions from search, pages,
  analytics and new mocks at once.
- **Repetition detection in layers.** Exact repeats by normalised hash, near repeats by number-masked word
  shingles, and same-concept questions by shared chapter and vocabulary. The thresholds were tuned against measured
  score distributions, and a reviewer confirms every link.
- **AI under review.** Chapter tags come from syllabus rules and verified neighbours first. A model is asked only when
  both are unsure, its answer must be one of the exam's real chapters, and nothing is published until a reviewer
  approves it.
- **A mock engine that does not lose answers.** Server deadline, versioned autosave with idempotency keys, an
  ordered offline queue, a grace window for answers made before time ran out, and safe takeover to another device.
- **Analyse your own paper.** Upload a PDF or text file. Its questions are extracted, matched against the bank
  privately, and can become a personal timed mock. Uploads never leave the owner's account.
- **Analytics that state their completeness.** Chapter frequency, subject weight by year, repetition and
  difficulty, always with the share of expected questions they are based on. They are marked insufficient below
  three verified papers.
- **Built for minors' data.** Under-18 accounts wait for a guardian's approval, consent is recorded against the
  notice version, and students can export or erase their data from the account page.

## Screenshots

| | |
| --- | --- |
| ![Question bank with answer check and verified solution](docs/images/question-bank.png) | ![Paper analytics with completeness note](docs/images/exam-analytics.png) |
| **Question bank:** answer first, then the key and a verified solution | **Paper analytics:** repetition and chapter frequency with completeness |
| ![Live mock test with palette and server timer](docs/images/mock-attempt.png) | ![Mock result by subject and chapter](docs/images/result.png) |
| **Live mock:** server timer, autosave status, palette with marked questions | **Result:** score with negative marks, subject and chapter accuracy |
| ![Uploaded paper matched against previous years](docs/images/upload-matches.png) | ![Reviewer queue with classifier evidence](docs/images/admin-review.png) |
| **Your paper:** each question matched to earlier years | **Review queue:** classifier evidence, similar questions, chapter confirmation |

<p align="center">
  <img src="docs/images/mock-mobile.png" alt="Mock test on a phone" width="260" />
  &nbsp;&nbsp;
  <img src="docs/images/mobile-bank.png" alt="Question bank on a phone" width="260" />
</p>

## Architecture

```mermaid
flowchart LR
  B[Browser] -->|"/api/v1/* same origin"| W[Next.js 16]
  W --> A[FastAPI]
  A --> P[(PostgreSQL 18<br/>data · job queue · AI cache · uploads)]
  K[Worker] --> P
  A & K -->|AI gateway only| C[(Claude API<br/>optional)]
```

Three processes share one database: no broker, cache server or object store. The design is described in
[docs/architecture.md](docs/architecture.md), which covers sessions, the data model, rights enforcement, repetition
detection, the AI gateway, the live exam path, documents, analytics and jobs.

| Layer | Stack |
| --- | --- |
| API | FastAPI, SQLAlchemy 2.1 (async) with asyncpg, Alembic, Pydantic 2, Argon2id, PyJWT, pypdf |
| AI | Provider-neutral gateway; optional Anthropic adapter (structured output, refusal fallbacks) |
| Web | Next.js 16 (App Router), React 19, TanStack Query, Tailwind CSS 4 |
| Data | PostgreSQL 18 |
| Quality | pytest against real PostgreSQL, ruff, mypy `--strict`, ESLint, GitHub Actions |

## Quick start

### With Docker

```bash
docker compose up --build -d
docker compose run --rm api alembic upgrade head
docker compose run --rm api examverse-seed
```

Open <http://localhost:3000>. The interactive API reference is at <http://localhost:8000/api/docs>.

### Local development

Prerequisites: Python 3.13, Node.js 24 with pnpm, and PostgreSQL 18 with a role that can create databases.

```bash
# Database (once)
psql -U postgres -c "CREATE ROLE examverse LOGIN PASSWORD 'examverse_dev_only' CREATEDB"
psql -U postgres -c "CREATE DATABASE examverse OWNER examverse"

# API and worker
cd apps/api
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
examverse-seed                                          # demo exam, papers and accounts
uvicorn examverse.main:app --reload --port 8000         # terminal 1
examverse-worker                                        # terminal 2

# Web app
cd apps/web
pnpm install
pnpm dev                                                # http://localhost:3000
```

Configuration is read from the environment or `apps/api/.env`; [.env.example](.env.example) lists every setting
with its default.

### Demo accounts

All use the password `examverse-demo`. The sign-in page can fill them in for you.

| Account | Role |
| --- | --- |
| `student@examverse.dev` | Student: practice, mocks, uploads, analytics |
| `reviewer@examverse.dev` | Reviewer: review queue, repetition links, sources |
| `admin@examverse.dev` | Admin: everything, plus rights, complaints, users and audit log |

The demo exam is GATE Computer Science with four papers (2022–2025) of **original practice questions** written for
this project. They are labelled *Demo data* everywhere. The set plants an exact repeat, near repeats with changed
numbers, and same-concept questions, so the repetition detector and reviewer workflow can be seen end to end. Two
2025 questions are left in the review queue.

### Using Claude (optional)

Everything works offline with the default `AI_PROVIDER=local`. To let the gateway ask Claude for low-confidence
chapter tags and step-by-step explanations:

```bash
pip install -e ".[dev]"            # the anthropic SDK is already a dependency
ant auth login                     # or set ANTHROPIC_API_KEY
export AI_PROVIDER=anthropic
```

Classification uses `claude-haiku-5-5` with a JSON schema whose chapter field is limited to the exam's real chapter
ids. Explanations use `claude-sonnet-5-5` with server-side refusal fallbacks. Every call is cached, metered against
`AI_MONTHLY_TOKEN_BUDGET` and guarded by a circuit breaker, and only question text is ever sent.

## API overview

| Area | Endpoints |
| --- | --- |
| Auth | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me`, guardian consent, `GET /me/data`, `DELETE /me` |
| Catalogue | `GET /exams`, `/exams/{slug}`, `/exams/{slug}/analytics`, `/exams/{slug}/questions` (filters, cursor pagination) |
| Practice | `GET /questions/{id}`, `POST /questions/{id}/check`, `POST /questions/{id}/explain`, bookmarks |
| Mocks | `POST /mocks`, `POST /mocks/from-document`, `POST /mocks/{id}/attempts`, `GET /attempts/{id}`, `POST /attempts/{id}/takeover`, `PUT /attempts/{id}/responses/{qid}`, `POST /attempts/{id}/submit`, `GET /attempts/{id}/result` |
| Documents | `POST /documents`, `GET /documents`, `GET /documents/{id}`, `DELETE /documents/{id}` |
| Editorial | Review queue, approve, reject, unpublish, repetition links, sources, complaints, users, audit log, system status |
| Public | `POST /copyright/complaints`, `GET /health/live`, `GET /health/ready`, `GET /ai/status` |

All paths are under `/api/v1`. Errors are RFC 9457 problem documents.

## Testing

```bash
cd apps/api
ruff check . && ruff format --check . && mypy src
pytest -q                      # creates and drops a throwaway database per run

cd apps/web
pnpm lint && pnpm build
```

The API suite runs against a real PostgreSQL. It covers similarity thresholds, scoring edge cases, PDF and text
extraction, the AI gateway's cache, budget and breaker, refresh-token reuse detection, guardian consent, rights
withdrawal, attempt versioning, idempotent saves, device takeover and the deadline grace window. CI also applies
the migrations up, down and up again, and fails if the models and migrations differ.

## Repository layout

```
apps/
  api/
    src/examverse/
      routers/        auth, catalogue, mocks, documents, admin
      services/       text, similarity, classify, extract, scoring, bank, attempts, documents, analytics, jobs
      ai/             gateway and the Anthropic adapter
      models.py       SQLAlchemy models
      seed_data.py    demo syllabus and original practice questions
    migrations/       Alembic
    tests/
  web/
    src/app/          public pages, student area, live exam, editorial console
    src/components/   question viewer, answer input, analytics tables, UI kit
docs/
  architecture.md
  research/           licences, legal and compliance, AI and documents, platform and data
```

## License

[MIT](LICENSE) © Shashwat Kumar Pandey
