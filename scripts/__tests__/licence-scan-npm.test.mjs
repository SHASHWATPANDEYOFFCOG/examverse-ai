// Exit criterion E6 for npm: the licence gate fails on a seeded GPL package that ships, and on unreviewed licences.
// Run with `node --test scripts/__tests__/`.
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";

const script = join(dirname(fileURLToPath(import.meta.url)), "..", "licence-scan-npm.mjs");

function scan(prod, all) {
  const dir = mkdtempSync(join(tmpdir(), "licence-scan-"));
  const fixture = join(dir, "fixture.json");
  writeFileSync(fixture, JSON.stringify({ prod, all }));
  return spawnSync(process.execPath, [script], {
    env: { ...process.env, LICENCE_SCAN_FIXTURE: fixture },
    encoding: "utf8",
  });
}

const pkg = (name) => ({ name, versions: ["1.0.0"] });

test("passes when everything is permissive", () => {
  const r = scan({ MIT: [pkg("left-pad")] }, { MIT: [pkg("left-pad")], "Apache-2.0": [pkg("dev-tool")] });
  assert.equal(r.status, 0, r.stdout + r.stderr);
});

test("fails on a GPL package that ships", () => {
  const r = scan({ "GPL-3.0-only": [pkg("seeded-gpl")] }, { "GPL-3.0-only": [pkg("seeded-gpl")] });
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stdout, /seeded-gpl.*FAIL \(denied licence ships\)/);
});

test("fails on AGPL hidden in an AND expression", () => {
  const r = scan({ "MIT AND AGPL-3.0-only": [pkg("mixed")] }, { "MIT AND AGPL-3.0-only": [pkg("mixed")] });
  assert.equal(r.status, 1);
});

test("only warns for a GPL dev-only tool", () => {
  const r = scan({}, { "GPL-2.0-only": [pkg("dev-only-gpl")] });
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.stdout, /dev-only-gpl.*warn/);
});

test("fails on an unreviewed licence", () => {
  const r = scan({ "Custom-Licence": [pkg("odd")] }, { "Custom-Licence": [pkg("odd")] });
  assert.equal(r.status, 1);
  assert.match(r.stdout, /odd.*needs review entry/);
});
