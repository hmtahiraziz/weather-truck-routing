import { describe, expect, it } from "vitest";
import type { Heatmap } from "../api/schema";
import { emphasis, gridSpacingMiles, heatKey, heatmapGeoJSON, heatWeight } from "./layers";

const heat: Heatmap = {
  hours: [0, 3600],
  points: [
    [-100, 40],
    [-99.8, 40],
  ],
  metrics: {
    risk: [
      [0, 3],
      [1, null],
    ],
    wind: [
      [5, 40],
      [10, 20],
    ],
    rain: [
      [0, 0],
      [0, 0],
    ],
    snow: [
      [0, 0],
      [0, 0],
    ],
  },
};

describe("heatmap layer data", () => {
  it("stores every hour of every metric on each point", () => {
    const fc = heatmapGeoJSON(heat);
    expect(fc.features).toHaveLength(2);
    expect(fc.features[1]!.properties![heatKey("risk", 0)]).toBe(3);
    expect(fc.features[1]!.properties![heatKey("risk", 1)]).toBeNull();
    expect(fc.features[0]!.properties![heatKey("wind", 1)]).toBe(10);
  });
  it("swaps only the property name when the hour changes", () => {
    expect(JSON.stringify(heatWeight("wind", 7))).toContain('"wind7"');
  });
  it("estimates grid spacing in miles", () => {
    expect(gridSpacingMiles(heat.points)).toBeCloseTo(0.2 * 69 * Math.cos((40 * Math.PI) / 180), 0);
  });
  it("emphasises the selected route", () => {
    expect(JSON.stringify(emphasis("B", null).lineWidth)).toContain('"B"');
  });
});
