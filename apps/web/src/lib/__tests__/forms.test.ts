import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

// Every form posts and uses SubmitButton: a submit that beats hydration must never become a GET that puts the
// fields (passwords included) in the URL, history and server logs.
const SRC = join(__dirname, "..", "..");

function sources(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = join(dir, e.name);
    if (e.isDirectory()) return e.name === "__tests__" ? [] : sources(p);
    return /\.tsx$/.test(e.name) ? [p] : [];
  });
}

const files = sources(SRC).map((p) => ({ p, s: readFileSync(p, "utf8") }));

describe("forms", () => {
  it("found the app's forms", () => {
    expect(files.filter(({ s }) => s.includes("<form")).length).toBeGreaterThanOrEqual(9);
  });

  it.each(files.filter(({ s }) => s.includes("<form")).map(({ p, s }) => [p.slice(SRC.length), s]))(
    "%s: every <form> posts",
    (_p, s) => {
      const tags = s.match(/<form\b[^>]*>/g) ?? [];
      for (const tag of tags) expect(tag).toContain('method="post"');
    },
  );

  it("no plain submit buttons", () => {
    const offenders = files.filter(({ s }) => /type="submit"/.test(s)).map(({ p }) => p.slice(SRC.length));
    expect(offenders).toEqual([]);
  });
});
