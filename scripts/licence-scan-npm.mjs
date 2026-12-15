#!/usr/bin/env node
/*
 * npm licence gate (project rules, "Licence gate"). Uses `pnpm licenses list` for the whole workspace.
 *  - DENIED copyleft/source-available licences fail the scan when the package ships (prod scope);
 *    in dev-only tooling they are reported but do not fail.
 *  - PERMISSIVE licences pass.
 *  - Anything else must have an entry in scripts/licence-allowlist.json with a reason, or the scan fails.
 * Usage: node scripts/licence-scan-npm.mjs [--json report.json]
 */
import { execSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");

const PERMISSIVE = new Set([
  "MIT",
  "ISC",
  "Apache-2.0",
  "BSD-2-Clause",
  "BSD-3-Clause",
  "0BSD",
  "CC0-1.0",
  "BlueOak-1.0.0",
  "Unlicense",
  "Zlib",
]);
const DENIED = /^(AGPL|GPL|SSPL|RSAL|FSL|BUSL|BSL-1\.1|Elastic|Commons-Clause|CPAL|OSL|EUPL)/i;

function list(prodOnly) {
  // Tests feed seeded package lists ({ prod, all } in `pnpm licenses list --json` shape) instead of the workspace.
  const fixture = process.env.LICENCE_SCAN_FIXTURE;
  if (fixture) return JSON.parse(readFileSync(fixture, "utf8"))[prodOnly ? "prod" : "all"];
  // Constant command line (no user input), run through the shell so the pnpm .cmd shim works on Windows.
  const out = execSync(`pnpm -r licenses list --json${prodOnly ? " --prod" : ""}`, {
    cwd: root,
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
  });
  return JSON.parse(out || "{}");
}

/** SPDX ids in an expression. OR picks the most permissive option; AND requires all. */
function classify(expr) {
  const clean = expr.replace(/[()]/g, " ").trim();
  if (/\sOR\s/i.test(clean)) {
    const options = clean.split(/\s+OR\s+/i).map((o) => classify(o));
    return options.includes("permissive") ? "permissive" : options.includes("review") ? "review" : "denied";
  }
  const ids = clean
    .split(/\s+AND\s+|\s+WITH\s+/i)
    .map((s) => s.trim())
    .filter(Boolean);
  if (ids.some((id) => DENIED.test(id))) return "denied";
  return ids.every((id) => PERMISSIVE.has(id)) ? "permissive" : "review";
}

function matches(pattern, name) {
  return pattern.endsWith("*") ? name.startsWith(pattern.slice(0, -1)) : pattern === name;
}

const allow = JSON.parse(readFileSync(join(root, "scripts", "licence-allowlist.json"), "utf8")).entries;
const prodNames = new Set(
  Object.values(list(true))
    .flat()
    .map((p) => p.name),
);
const all = list(false);

const rows = [];
for (const [licence, pkgs] of Object.entries(all)) {
  for (const p of pkgs) {
    const scope = prodNames.has(p.name) ? "prod" : "dev";
    const cls = classify(licence);
    const entry = allow.find((e) => matches(e.package, p.name) && e.licence === licence);
    let status;
    if (cls === "permissive") status = "ok";
    else if (cls === "denied")
      status = scope === "prod" ? "FAIL (denied licence ships)" : "warn (denied licence, dev only)";
    else if (!entry) status = "FAIL (needs review entry)";
    else if (entry.approval === "pending") status = "FAIL (owner approval pending)";
    else status = "ok (allow-listed)";
    rows.push({ name: p.name, versions: p.versions ?? [p.version], licence, scope, status });
  }
}

const counts = rows.reduce((acc, r) => ((acc[r.licence] = (acc[r.licence] ?? 0) + 1), acc), {});
console.log(`npm packages scanned: ${rows.length} (${prodNames.size} in production scope)`);
for (const [l, n] of Object.entries(counts).sort((a, b) => b[1] - a[1]))
  console.log(`  ${String(n).padStart(4)}  ${l}`);
const notable = rows.filter((r) => r.status !== "ok");
if (notable.length) {
  console.log("\nNon-permissive packages:");
  for (const r of notable)
    console.log(`  [${r.scope}] ${r.name}@${r.versions.join(",")}  ${r.licence}  -> ${r.status}`);
}
const jsonAt = process.argv.indexOf("--json");
if (jsonAt > 0) writeFileSync(process.argv[jsonAt + 1], JSON.stringify(rows, null, 2));
const failures = rows.filter((r) => r.status.startsWith("FAIL"));
if (failures.length) {
  console.error(`\nLicence gate FAILED: ${failures.length} package(s).`);
  process.exit(1);
}
console.log("\nLicence gate passed.");
