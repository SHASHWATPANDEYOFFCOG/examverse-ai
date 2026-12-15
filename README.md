# ExamVerse AI

A mobile-first preparation platform for Indian competitive exams: a verified, rights-cleared bank of previous-year
questions, AI classification under human review, repetition detection, server-authoritative mock exams and honest
analytics.

## Where to start

| Path | Purpose |
| --- | --- |
| `docs/PROJECT_RULES.md` | Standing project rules that apply to every change |
| `docs/rules/*.md` | Area rules: backend, frontend, content and rights, testing |
| `docs/spec/MASTER_SPEC.md` | Full consolidated specification (Parts A–M) |
| `docs/research/*.md` | Research and sources: licences, legal and compliance, AI and documents, platform and data |
| `docs/PROGRESS.md` | Current milestone, what is done, what is next, open questions |

Keep API keys in a local `.env` file (copy `.env.example`). Never commit `.env`.

## Project status

Milestone 1 (foundation) is complete; Milestone 2 (catalogue and question bank) is in progress on
`milestone/2-catalogue`. Plan: `docs/ROADMAP.md`. Decisions: `docs/ARCHITECTURE_DECISIONS.md`.
Milestone plans and reports: `docs/milestones/`.

| Area | Documents |
| --- | --- |
| Product | `docs/PRD.md`, `docs/WIREFRAMES.md`, `docs/DESIGN_SYSTEM.md`, `docs/ACCESSIBILITY_GUIDELINES.md` |
| Architecture | `docs/SYSTEM_ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md`, `docs/API_DOCUMENTATION.md`, `docs/AI_GATEWAY.md`, `docs/DOCUMENT_PIPELINE.md`, `docs/PWA_OFFLINE_STRATEGY.md` |
| Rights, privacy, security | `docs/CONTENT_RIGHTS_POLICY.md`, `docs/PRIVACY_AND_DPDP.md`, `docs/SECURITY_MODEL.md`, `docs/security/ASVS_5.0_L2_MAPPING.md` |
| Quality and operations | `docs/NFR_REQUIREMENTS.md`, `docs/PERFORMANCE_BUDGET.md`, `docs/RELIABILITY_PLAN.md`, `docs/SCALABILITY_PLAN.md`, `docs/DISASTER_RECOVERY.md`, `docs/TEST_STRATEGY.md`, `docs/LOAD_TEST_PLAN.md`, `docs/LOAD_TEST_RESULTS.md`, `docs/INCIDENT_RESPONSE.md` |
| Delivery | `docs/DEPENDENCY_REGISTER.md`, `docs/DEPLOYMENT_OPTIONS.md`, `docs/DEPLOYMENT_GUIDE.md` |

## Repository layout

| Path | Contents |
| --- | --- |
| `apps/web` | Next.js app (public, student, admin) |
| `apps/api` | FastAPI app, one package per module |
| `apps/worker` | Celery workers |
| `packages/ui` | Design tokens and component library |
| `packages/api-client` | Typed client generated from the OpenAPI document |
| `infra` | Docker, compose and deployment files |
| `tests/e2e`, `tests/load` | End-to-end, responsive and load tests |
| `scripts` | Repository checks (licence gates and similar) |
