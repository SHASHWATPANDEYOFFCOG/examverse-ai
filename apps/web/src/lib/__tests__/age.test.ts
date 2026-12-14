import { ageOn, isAdult } from "@/lib/age";

const on = (y: number, m: number, d: number) => new Date(y, m - 1, d);

describe("ageOn / isAdult", () => {
  it("turns 18 on the birthday, not the day before", () => {
    expect(isAdult("2008-12-15", on(2026, 12, 14))).toBe(false);
    expect(isAdult("2008-12-15", on(2026, 12, 15))).toBe(true);
  });

  it("handles a 29 February birthday in a non-leap year", () => {
    expect(ageOn("2008-02-29", on(2026, 2, 28))).toBe(17);
    expect(ageOn("2008-02-29", on(2026, 3, 1))).toBe(18);
  });

  it.each(["", "15-12-2008", "2008/12/15", "2008-1-5", "not a date"])("rejects malformed %j", (dob) => {
    expect(ageOn(dob)).toBeNull();
    expect(isAdult(dob)).toBe(false);
  });
});
