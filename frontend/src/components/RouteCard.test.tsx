import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Route } from "../api/schema";
import { useUi } from "../store";
import { RouteCard } from "./RouteCard";

const route: Route = {
  id: "B",
  source: "osrm",
  distance_miles: 524.5,
  duration_s: 9 * 3600 + 44 * 60,
  arrival_at: "2026-12-10T05:14:00Z",
  polyline: [
    [-105, 39.7],
    [-111.9, 40.8],
  ],
  polyline_miles: [0, 524.5],
  segments: [],
  checkpoints: [],
  summary: {
    rank: 1,
    miles_by_level: { LOW: 400, MODERATE: 74.5, HIGH: 50, SEVERE: 0, NO_TRAVEL: 0 },
    no_data_miles: 0,
    avg_risk: 0.33,
    max_level: "HIGH",
  },
};

describe("RouteCard", () => {
  it("shows the summary and selects the route on click", async () => {
    render(<RouteCard route={route} recommended />);
    expect(screen.getByText("★ Recommended")).toBeInTheDocument();
    expect(screen.getByText("9h 44m")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /High 50 mi/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Route B, recommended/ }));
    expect(useUi.getState().selectedRouteId).toBe("B");
  });
});
