#!/usr/bin/env node
/*
 * JS budget check (docs/PERFORMANCE_BUDGET.md §3). Run after `next build`.
 * First-load JS of a route = the root main files + the client entry chunks of its layouts and page, gzipped.
 * Exceeding a budget by any amount fails; raising a budget needs an ADR.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";
import vm from "node:vm";

const NEXT = fileURLToPath(new URL("../.next", import.meta.url));
const KB = 1024;
// Budgets from docs/PERFORMANCE_BUDGET.md §3 (ADR-027).
const FRAMEWORK_BUDGET = 135 * KB;
const SHARED_BUDGET = 175 * KB;
// First matching rule wins. The mock attempt route arrives in M5 and is checked from then on.
const RULES = [
  { name: "mock attempt", test: /\/attempts?(\/|$)/, budget: 170 * KB },
  { name: "admin", test: /^\/admin(\/|$)/, budget: 350 * KB },
  { name: "dashboard", test: /^\/(dashboard|guardian)(\/|$)/, budget: 250 * KB },
  { name: "public form", test: /^\/(login|register|forgot-password|reset-password)$/, budget: 225 * KB },
  { name: "public content", test: /.*/, budget: 180 * KB },
];

const gz = new Map();
function gzipped(file) {
  if (!gz.has(file)) gz.set(file, gzipSync(readFileSync(join(NEXT, file)), { level: 9 }).length);
  return gz.get(file);
}

function manifests(dir) {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    if (statSync(p).isDirectory()) return manifests(p);
    return f === "page_client-reference-manifest.js" ? [p] : [];
  });
}

function routeOf(file) {
  const rel = relative(join(NEXT, "server", "app"), file)
    .split(sep)
    .slice(0, -1);
  const parts = rel.filter((s) => !(s.startsWith("(") && s.endsWith(")")));
  return "/" + parts.join("/");
}

function load(file) {
  const ctx = { globalThis: {}, self: {} };
  ctx.globalThis = ctx;
  vm.runInNewContext(readFileSync(file, "utf8"), ctx);
  return Object.values(ctx.__RSC_MANIFEST)[0];
}

const build = JSON.parse(readFileSync(join(NEXT, "build-manifest.json"), "utf8"));
const root = build.rootMainFiles;
const sum = (files) => [...new Set(files)].reduce((n, f) => n + gzipped(f), 0);

let failed = 0;
const rows = [];
let shared = 0;
for (const file of manifests(join(NEXT, "server", "app"))) {
  const route = routeOf(file);
  if (route.startsWith("/_")) continue;
  const m = load(file);
  const entries = m.entryJSFiles;
  const layout = entries["[project]/apps/web/src/app/layout"] ?? [];
  shared = Math.max(shared, sum([...root, ...layout]));
  const all = [...root, ...Object.values(entries).flat()];
  const size = sum(all);
  const rule = RULES.find((r) => r.test.test(route));
  const ok = size <= rule.budget;
  failed += !ok;
  rows.push({ route, group: rule.name, size, budget: rule.budget, ok });
}

const f = (n) => `${(n / KB).toFixed(1)} KB`;
const framework = sum(root);
console.log(
  `framework (Next root files): ${f(framework)} / ${f(FRAMEWORK_BUDGET)} ${framework <= FRAMEWORK_BUDGET ? "ok" : "OVER"}`,
);
failed += framework > FRAMEWORK_BUDGET;
console.log(
  `shared (framework + shell): ${f(shared)} / ${f(SHARED_BUDGET)} ${shared <= SHARED_BUDGET ? "ok" : "OVER"}`,
);
failed += shared > SHARED_BUDGET;
for (const r of rows.sort((a, b) => a.route.localeCompare(b.route))) {
  console.log(
    `${r.ok ? "ok  " : "OVER"}  ${r.route.padEnd(30)} ${f(r.size).padStart(9)} / ${f(r.budget)}  (${r.group})`,
  );
}
if (!rows.length) {
  console.error("No routes found: run `next build` first.");
  process.exit(2);
}
if (failed) {
  console.error(`\nBundle budget FAILED (${failed}).`);
  process.exit(1);
}
console.log("\nBundle budget passed.");
