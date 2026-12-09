import { describe, expect, it } from "vitest";
import type { Route } from "../api/schema";
import { interp, truckAt } from "./trip";

describe("interp", () => {
  it("interpolates and clamps", () => {
    expect(interp([0, 10], [0, 100], 2.5)).toBe(25);
    expect(interp([0, 10], [0, 100], -1)).toBe(0);
    expect(interp([0, 10], [0, 100], 11)).toBe(100);
  });
});

const t0 = Date.parse("2026-12-10T12:00:00Z");
const route = {
  id: "A",
  polyline: [
    [-100, 40],
    [-99, 40],
    [-98, 40],
  ],
  polyline_miles: [0, 50, 100],
  checkpoints: [
    { mile: 0, eta: new Date(t0).toISOString() },
    { mile: 50, eta: new Date(t0 + 3600_000).toISOString() },
    { mile: 100, eta: new Date(t0 + 2 * 3600_000).toISOString() },
  ],
} as unknown as Route;

describe("truckAt", () => {
  it("is at the origin before departure", () => {
    expect(truckAt(route, t0 - 1)).toEqual({ status: "before", lonlat: [-100, 40] });
  });
  it("follows the checkpoint ETAs along the polyline", () => {
    const s = truckAt(route, t0 + 1.5 * 3600_000);
    expect(s.status).toBe("driving");
    expect(s.lonlat[0]).toBeCloseTo(-98.5);
  });
  it("is at the destination after arrival", () => {
    expect(truckAt(route, t0 + 3 * 3600_000).status).toBe("arrived");
  });
});
