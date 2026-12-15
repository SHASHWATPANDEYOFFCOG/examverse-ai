import { readdirSync, readFileSync } from "node:fs";
import { join, sep } from "node:path";

// Every form posts and uses SubmitButton: a submit that beats hydration must never become a GET that puts the
// fields (passwords included) in the URL, history and server logs. The single exception is FilterForm
// (components/filter-form.tsx): public search and filter forms that must work before hydration. Files that use it
// may hold no password or email field, and its plain submit button lives only in that component.
const FILTER_FORM = join("components", "filter-form.tsx");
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
      for (const tag of tags) {
        if (tag.includes('method="get"')) expect(tag).toContain("data-filter-form");
        else expect(tag).toContain('method="post"');
      }
    },
  );

  it("no plain submit buttons outside the filter form component", () => {
    const offenders = files
      .filter(({ p, s }) => /type="submit"/.test(s) && !p.endsWith(FILTER_FORM))
      .map(({ p }) => p.slice(SRC.length));
    expect(offenders).toEqual([]);
  });

  it("GET forms appear only through FilterForm and never next to personal or secret fields", () => {
    const getForms = files.filter(({ s }) => /method="get"/.test(s)).map(({ p }) => p.slice(SRC.length));
    expect(getForms).toEqual([`${sep}${FILTER_FORM}`]);
    for (const { p, s } of files.filter(({ s }) => s.includes("<FilterForm"))) {
      expect(s, p).not.toMatch(/type="(password|email)"|autoComplete="(current-|new-)?password"/);
    }
  });
});
