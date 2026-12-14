#!/usr/bin/env node
// Runs the Playwright suite against a throwaway stack: builds the web app (unless E2E_SKIP_BUILD=1), then hands
// control to apps/api/scripts/e2e_stack.py, which starts PostgreSQL + API, seeds, runs Playwright and cleans up.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const apiDir = join(root, "apps", "api");
const python = [join(apiDir, ".venv", "Scripts", "python.exe"), join(apiDir, ".venv", "bin", "python")].find(
  existsSync,
);
if (!python) {
  console.error("apps/api/.venv not found: run `uv sync` in apps/api first.");
  process.exit(2);
}
const shell = process.platform === "win32";
const run = (cmd, args, opts = {}) => spawnSync(cmd, args, { stdio: "inherit", shell, ...opts }).status ?? 1;

if (process.env.E2E_SKIP_BUILD !== "1") {
  const status = run("pnpm", ["--filter", "@examverse/web", "build"], { cwd: root });
  if (status !== 0) process.exit(status);
}
const extra = process.argv.slice(2);
process.exit(
  run(
    python,
    ["scripts/e2e_stack.py", "--", "pnpm", "--dir", join(root, "tests", "e2e"), "exec", "playwright", "test", ...extra],
    {
      cwd: apiDir,
      shell: false,
    },
  ),
);
