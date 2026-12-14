# ExamVerse AI — Deployment guide

Status: **skeleton** (14 December 2026). Nothing is deployable yet. This guide is completed in M1 (local) and M8
(staging/production) once the owner chooses a hosting option (`DEPLOYMENT_OPTIONS.md`, Q4). Deployments, pushes and
production migrations happen only with the owner's explicit approval.

## 1. Local development (filled in M1)

Prerequisites (to install): Docker Engine or Docker Desktop (licence check pending, Q2), Node 24 LTS, pnpm 12.29.0,
uv 0.13.15 (installs Python 3.13). Commands will be listed here and verified in the M1 report.

Note: the project folder is inside OneDrive. OneDrive syncing `node_modules`, `.venv` and Docker volumes is slow and
can corrupt files; moving the repository outside OneDrive (e.g. `C:\dev\examverse`) is recommended before M1.

## 2. Environments

| Environment | Purpose | Data | Keys |
| --- | --- | --- | --- |
| local | Development | Demo data only | Developer `.env` (never committed) |
| ci | Automated tests | Fixtures | CI secrets, recorded AI responses |
| staging | Pre-production, load and drills | Demo data only | Separate account and keys |
| production | Live | Real | Separate account, ZDR OpenAI org, Gemini disabled |

## 3. Release process (M8)

Build images (pinned by digest) → container scan → deploy to staging → smoke → canary → production → post-deploy
health checks with automatic rollback. Migrations follow expand → migrate → contract; never an untested breaking
migration against production.

## 4. Rollback

Redeploy the previous image tag; the database stays on the expanded schema (backward compatible). Drill R2 proves it.
