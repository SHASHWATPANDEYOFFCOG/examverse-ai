#!/usr/bin/env node
/*
 * Static checks for infra/compose/compose.yaml and the Dockerfiles it builds (used until Docker is available
 * locally, and in CI before `docker compose config`). Not a substitute for running the stack.
 */
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const pnpmDir = join(root, "node_modules", ".pnpm");
const jsYamlDir = readdirSync(pnpmDir).find((d) => /^js-yaml@4\./.test(d));
if (!jsYamlDir) throw new Error("js-yaml 4 not found in node_modules/.pnpm (run pnpm install)");
const yaml = createRequire(import.meta.url)(join(pnpmDir, jsYamlDir, "node_modules", "js-yaml"));

const composePath = join(root, "infra", "compose", "compose.yaml");
const composeDir = dirname(composePath);
const doc = yaml.load(readFileSync(composePath, "utf8"));
const envExample = readFileSync(join(root, ".env.example"), "utf8");
const documented = new Set([...envExample.matchAll(/^#?\s*([A-Z][A-Z0-9_]+)=/gm)].map((m) => m[1]));

const openapi = JSON.parse(readFileSync(join(root, "packages", "api-client", "openapi.json"), "utf8"));
const apiPaths = new Set(Object.keys(openapi.paths ?? {}));

const errors = [];
const err = (m) => errors.push(m);
const SECRETISH = /(PASSWORD|SECRET|_KEY|TOKEN|PEM)/;
const HARDENED = ["api", "exam", "web", "migrate"];
const HEALTH = ["postgres", "valkey", "api", "exam", "web"];

const services = doc.services ?? {};
for (const [name, svc] of Object.entries(services)) {
  if (!svc.image && !svc.build) err(`${name}: no image or build`);
  if (svc.image && !svc.build) {
    const tag = svc.image.split(":")[1];
    if (!tag || tag === "latest") err(`${name}: image ${svc.image} must be pinned to a version`);
  }
  if (svc.build) {
    const df = resolve(composeDir, svc.build.context ?? ".", svc.build.dockerfile ?? "Dockerfile");
    if (!existsSync(df)) err(`${name}: Dockerfile ${df} not found`);
  }
  for (const p of svc.ports ?? [])
    if (!String(p).startsWith("127.0.0.1:")) err(`${name}: port ${p} must bind to 127.0.0.1`);
  for (const [k, v] of Object.entries(svc.environment ?? {})) {
    const value = String(v);
    if (SECRETISH.test(k) && !value.includes("${")) err(`${name}: ${k} has a literal value; use \${VAR} from .env`);
    if (/:\/\/[^:/\s]+:[^@$\s]+@/.test(value)) err(`${name}: ${k} embeds a literal password in a URL`);
  }
  for (const dep of Object.keys(svc.depends_on ?? {}))
    if (!services[dep]) err(`${name}: depends_on unknown service ${dep}`);
  for (const vol of svc.volumes ?? []) {
    const src = String(vol).split(":")[0];
    if (src.startsWith(".") && !existsSync(resolve(composeDir, src))) err(`${name}: bind mount source ${src} missing`);
    if (!src.startsWith(".") && !(doc.volumes && src in doc.volumes)) err(`${name}: named volume ${src} not declared`);
  }
  if (HARDENED.includes(name)) {
    if (svc.read_only !== true) err(`${name}: must be read_only`);
    if (!(svc.security_opt ?? []).includes("no-new-privileges:true")) err(`${name}: needs no-new-privileges`);
    if (!(svc.cap_drop ?? []).includes("ALL")) err(`${name}: must drop all capabilities`);
  }
  if (HEALTH.includes(name) && !svc.healthcheck) err(`${name}: needs a healthcheck`);
  // An HTTP healthcheck against the API must name a route the API actually serves, or the service never becomes
  // healthy and everything that depends on it never starts.
  for (const m of JSON.stringify(svc.healthcheck?.test ?? "").matchAll(/http:\/\/127\.0\.0\.1:8000(\/[^'"\s]*)/g))
    if (!apiPaths.has(m[1])) err(`${name}: healthcheck path ${m[1]} is not an API route`);
}

const raw = readFileSync(composePath, "utf8");
for (const m of raw.matchAll(/\$\{([A-Z][A-Z0-9_]*)/g))
  if (!documented.has(m[1])) err(`\${${m[1]}} is not documented in .env.example`);

const apiDockerfile = readFileSync(join(root, "apps/api/Dockerfile"), "utf8");
// uvicorn's own access log writes raw paths, queries and client IPs (guardian tokens, searched emails): ADR-030.
if (!/^CMD .*"--no-access-log"/m.test(apiDockerfile)) err("apps/api/Dockerfile: uvicorn must run with --no-access-log");
// The image must not fall back to development settings (dev mailbox, stub guardian verifier) when a deploy forgets.
if (!/^ENV .*\bEXAMVERSE_ENVIRONMENT=production\b/m.test(apiDockerfile))
  err("apps/api/Dockerfile: must default EXAMVERSE_ENVIRONMENT to production");

for (const df of ["apps/api/Dockerfile", "apps/web/Dockerfile"]) {
  const text = readFileSync(join(root, df), "utf8");
  if (!/^USER\s+(?!root)\S+/m.test(text)) err(`${df}: final stage must run as a non-root USER`);
  for (const line of text.split("\n")) {
    const m = /^COPY\s+(?!--from)(?:--\S+\s+)*(.+)\s+\S+$/.exec(line.trim());
    if (!m) continue;
    for (const src of m[1].trim().split(/\s+/))
      if (!existsSync(join(root, src))) err(`${df}: COPY source ${src} missing`);
  }
}

console.log(`compose: ${Object.keys(services).length} services checked (${Object.keys(services).join(", ")})`);
if (errors.length) {
  for (const e of errors) console.error(`  FAIL ${e}`);
  process.exit(1);
}
console.log("Static compose/Dockerfile checks passed (the stack itself has not been run: no Docker on this machine).");
