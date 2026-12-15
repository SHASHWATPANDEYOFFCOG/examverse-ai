# infra

Local stack, reverse proxy and CI for ExamVerse AI. Deployment targets and costs: `docs/DEPLOYMENT_OPTIONS.md`;
step-by-step deployment: `docs/DEPLOYMENT_GUIDE.md`.

> **Status (Milestone 1):** the Compose stack is written and statically checked (`node scripts/validate-compose.mjs`:
> pinned images, no literal secrets, loopback-only ports, hardening on every service), and the Caddyfile is validated
> with Caddy 2.11.9. The stack **has not been started yet**: this development machine has no Docker (PROGRESS Q2).
> The first `docker compose up` is a pending check.

## Layout

| Path | What it is |
| --- | --- |
| `compose/compose.yaml` | Local stack: PostgreSQL 18 + pgvector, Valkey, SeaweedFS (S3 API), ClamAV, `migrate` job, `api` and `exam` pools, `web`, Caddy |
| `compose/postgres-init/01-roles.sh` | First start of an empty volume only: creates `examverse_owner` and the login users `examverse_app`, `examverse_exam`, and the database |
| `caddy/Caddyfile` | One origin for the browser: `/api/v1/*` → `api`, everything else → `web`; access log without tokens, query strings or full IPs (ADR-030) |
| `../.github/workflows/ci.yml` | CI: secrets scan, backend, frontend, end-to-end (not yet run on GitHub: no remote configured) |

## Run the stack locally

Prerequisites: Docker Engine (WSL2 on Windows, PROGRESS Q2) with Compose v2.

```sh
cp .env.example .env                                   # then fill in the database passwords
apps/api/.venv/Scripts/python apps/api/scripts/dev_keys.py .env   # adds JWT, encryption and HMAC keys (refuses if present)
docker compose --env-file .env -f infra/compose/compose.yaml up --build
```

Then open <http://localhost:8080>. Only Caddy (8080), PostgreSQL (5432) and Valkey (6379) are published, all on
127.0.0.1.

Start order (enforced by `depends_on` conditions): healthy `postgres` → `migrate` runs to completion (Alembic
upgrade, then `python -m examverse_api.ops.grants`, which grants `app_rw`/`app_exam` membership to the login users)
→ `api` and `exam` (also wait for healthy `valkey`) → `web` → `caddy`.

Under-18 registration is off by default (`identity.minor_registration.enabled`). Locally, an admin with two-step
sign-in can turn it on with `PATCH /api/v1/admin/feature-flags/identity.minor_registration.enabled` (the admin page
shows flags read-only in M1). It stays off in production until the guardian verification method is decided (PROGRESS Q5).

## Rules that apply here

- Secrets come from `.env` (never committed) or the host's secret store; `compose.yaml` holds none.
- Images are pinned to exact versions; each one is in `docs/DEPENDENCY_REGISTER.md`. ClamAV (GPL-2.0) runs as a
  separate, unmodified container (written approval, PROGRESS Q3).
- The exam pool (`exam`) will receive `/api/v1/attempts*` once Milestone 5 adds them (commented route in the
  Caddyfile).
