# scripts

Repository-level developer scripts. Each one states its purpose in its header comment. API-specific scripts live in
`apps/api/scripts/`.

| Script | What it does | How to run |
| --- | --- | --- |
| `e2e.mjs` | Builds the web app, unless `E2E_SKIP_BUILD=1`. Then it runs `apps/api/scripts/e2e_stack.py`, which starts a throwaway PostgreSQL database and the API, seeds them, runs Playwright and cleans up | `pnpm e2e` |
| `licence-scan-npm.mjs` | npm licence gate: a denied licence in a shipped package fails; unknown licences need an entry in `licence-allowlist.json`. `LICENCE_SCAN_FIXTURE` swaps in test data | `pnpm licence-scan` |
| `licence-allowlist.json` | Reviewed exceptions for the npm licence gate, each with a reason | (data) |
| `validate-compose.mjs` | Static checks of `infra/compose/compose.yaml` and the Dockerfiles: healthchecks hit real API routes, and the API image runs as production without an access log. Not a substitute for running the stack | `node scripts/validate-compose.mjs` |
| `contrast.py` | WCAG contrast of the design-token pairs in both themes; exits 1 on a failure | `python scripts/contrast.py` |
| `check_package.py` | Read-only lookup of version, licence, release date and OSV advisories, for `/licence-check` | `python scripts/check_package.py pypi:fastapi npm:next` |
| `__tests__/` | `node:test` tests for these scripts | `pnpm test:scripts` |

None of these scripts seeds demo data. Demo data arrives with M2 and must carry `is_demo = true` and a visible label.
