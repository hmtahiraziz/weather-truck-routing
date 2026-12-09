import { create } from "zustand";
import type { HeatMetric } from "./api/schema";

/**
 * UI state only (server data lives in TanStack Query).
 * The map subscribes to slices imperatively, so slider moves never re-render React trees.
 */
interface UiState {
  selectedRouteId: string | null;
  hoveredRouteId: string | null;
  focusedCheckpoint: { routeId: string; index: number } | null;
  hour: number; // 0–48, offset from the heatmap's first hour
  metric: HeatMetric;
  heatmapVisible: boolean;
  playing: boolean;
  selectRoute: (id: string | null) => void;
  hoverRoute: (id: string | null) => void;
  focusCheckpoint: (routeId: string, index: number) => void;
  clearFocus: () => void;
  setHour: (h: number) => void;
  setMetric: (m: HeatMetric) => void;
  setHeatmapVisible: (v: boolean) => void;
  setPlaying: (p: boolean) => void;
}

export const useUi = create<UiState>((set) => ({
  selectedRouteId: null,
  hoveredRouteId: null,
  focusedCheckpoint: null,
  hour: 0,
  metric: "risk",
  heatmapVisible: true,
  playing: false,
  selectRoute: (id) => set({ selectedRouteId: id, focusedCheckpoint: null }),
  hoverRoute: (id) => set({ hoveredRouteId: id }),
  focusCheckpoint: (routeId, index) => set({ selectedRouteId: routeId, focusedCheckpoint: { routeId, index } }),
  clearFocus: () => set({ focusedCheckpoint: null }),
  setHour: (h) => set({ hour: Math.max(0, Math.min(48, Math.round(h))) }),
  setMetric: (metric) => set({ metric }),
  setHeatmapVisible: (heatmapVisible) => set({ heatmapVisible }),
  setPlaying: (playing) => set({ playing }),
}));
