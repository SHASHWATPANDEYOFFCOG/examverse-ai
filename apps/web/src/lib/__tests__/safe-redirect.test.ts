import { safeNext } from "@/lib/safe-redirect";

describe("safeNext", () => {
  it.each([
    ["/dashboard/privacy", "/dashboard/privacy"],
    ["/guardian?tab=1#x", "/guardian?tab=1#x"],
    ["/a/../dashboard", "/dashboard"],
  ])("keeps same-origin path %s", (input, expected) => {
    expect(safeNext(input)).toBe(expected);
  });

  it.each([
    null,
    undefined,
    "",
    "dashboard",
    "https://evil.example/x",
    "//evil.example",
    "/\\evil.example",
    "\\\\evil.example",
    "/\t/evil.example",
    "/\n/evil.example",
    "/\r\n/evil.example",
    "javascript:alert(1)",
    // Dot segments that normalise to a protocol-relative path (security review M1).
    "/.//evil.example",
    "/..//evil.example",
    "/%2e//evil.example",
    "/./\\evil.example",
    "/a/..//evil.example/login",
  ])("rejects %j", (input) => {
    expect(safeNext(input)).toBe("/dashboard");
  });

  it("uses the given fallback", () => {
    expect(safeNext("//evil.example", "/")).toBe("/");
  });
});
