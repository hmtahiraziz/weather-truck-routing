import { describe, expect, it } from "vitest";
import { defaultDeparture, formatDuration, formatMiles } from "./format";

describe("format", () => {
  it("formats durations", () => {
    expect(formatDuration(9 * 3600 + 5 * 60)).toBe("9h 05m");
    expect(formatDuration(45 * 60)).toBe("45m");
  });
  it("formats miles", () => {
    expect(formatMiles(1234.4)).toMatch(/1.234 mi/);
  });
  it("rounds the default departure to the next half hour, at least 15 min ahead", () => {
    const d = defaultDeparture(new Date(2026, 0, 1, 10, 20));
    expect([d.getHours(), d.getMinutes()]).toEqual([11, 0]);
    const e = defaultDeparture(new Date(2026, 0, 1, 10, 5));
    expect([e.getHours(), e.getMinutes()]).toEqual([10, 30]);
  });
});
