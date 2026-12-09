import type {
  ExpressionSpecification,
  HeatmapLayerSpecification,
  LayerSpecification,
} from "maplibre-gl";
import type { Heatmap, HeatMetric, Plan } from "../api/schema";
import { levelColor, RISK_COLOR } from "../lib/risk";

type FC = GeoJSON.FeatureCollection;
const fc = (features: GeoJSON.Feature[]): FC => ({ type: "FeatureCollection", features });
export const EMPTY: FC = fc([]);

// ---------------------------------------------------------------- routes
export function routeSegmentsGeoJSON(plan: Plan): FC {
  return fc(
    plan.routes.flatMap((r) =>
      r.segments.map((s) => ({
        type: "Feature" as const,
        properties: { routeId: r.id, color: levelColor(s.level) },
        geometry: { type: "LineString" as const, coordinates: s.coordinates },
      })),
    ),
  );
}

export function routeLinesGeoJSON(plan: Plan): FC {
  return fc(
    plan.routes.map((r) => ({
      type: "Feature",
      properties: { routeId: r.id },
      geometry: { type: "LineString", coordinates: r.polyline },
    })),
  );
}

export function checkpointsGeoJSON(plan: Plan): FC {
  return fc(
    plan.routes.flatMap((r) =>
      r.checkpoints.map((c, index) => ({
        type: "Feature" as const,
        properties: { routeId: r.id, index, color: levelColor(c.level) },
        geometry: { type: "Point" as const, coordinates: [c.lon, c.lat] },
      })),
    ),
  );
}

/** One label per route, placed where routes are most likely to be apart (~45% along). */
export function routeLabelsGeoJSON(plan: Plan): FC {
  return fc(
    plan.routes.map((r) => {
      const target = r.distance_miles * 0.45;
      const i = Math.max(0, r.polyline_miles.findIndex((m) => m >= target));
      return {
        type: "Feature",
        properties: { routeId: r.id, label: r.id },
        geometry: { type: "Point", coordinates: r.polyline[i]! },
      };
    }),
  );
}

/** Paint expressions that emphasise the selected / hovered route. */
export function emphasis(selected: string | null, hovered: string | null) {
  const isSel: ExpressionSpecification = ["==", ["get", "routeId"], selected ?? ""];
  const isHov: ExpressionSpecification = ["==", ["get", "routeId"], hovered ?? ""];
  const pick = (sel: number, hov: number, rest: number): ExpressionSpecification => [
    "case",
    isSel,
    sel,
    isHov,
    hov,
    rest,
  ];
  return {
    lineWidth: pick(6, 5, 3.5),
    casingWidth: pick(10, 8, 6),
    lineOpacity: pick(1, 0.9, 0.45),
    casingOpacity: pick(0.9, 0.7, 0.25),
    sortKey: pick(2, 1, 0),
    cpRadius: pick(6, 4.5, 3.5),
    cpOpacity: pick(1, 0.85, 0.45),
    labelOpacity: pick(1, 1, 0.65),
  };
}

export const ROUTE_LAYERS: LayerSpecification[] = [
  {
    id: "route-casing",
    type: "line",
    source: "route-lines",
    layout: { "line-join": "round", "line-cap": "round" },
    paint: { "line-color": "#0b2a33", "line-width": 6 },
  },
  {
    id: "route-seg",
    type: "line",
    source: "route-segs",
    layout: { "line-join": "round", "line-cap": "round" },
    paint: { "line-color": ["get", "color"], "line-width": 3.5 },
  },
  {
    id: "route-hit",
    type: "line",
    source: "route-lines",
    paint: { "line-color": "#000", "line-width": 18, "line-opacity": 0 },
  },
  {
    id: "checkpoints",
    type: "circle",
    source: "checkpoints",
    paint: {
      "circle-color": ["get", "color"],
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 1.5,
      "circle-radius": 4,
    },
  },
  {
    id: "route-labels",
    type: "symbol",
    source: "route-labels",
    layout: {
      "text-field": ["get", "label"],
      "text-font": ["Noto Sans Bold"],
      "text-size": 13,
      "text-allow-overlap": true,
      "text-offset": [0, -1.4],
    },
    paint: { "text-color": "#ffffff", "text-halo-color": "#0b3c49", "text-halo-width": 7 },
  },
];

// ---------------------------------------------------------------- heatmap
/**
 * Every metric is mapped onto the same 0–1 scale whose quarters line up with
 * the risk bands (Moderate 0.25, High 0.5, Severe 0.75, No Travel 1), so a
 * single colour ramp reads the same for risk, wind, rain and snow.
 * Calm values get a small weight so the corridor shows a faint green wash.
 */
const STOPS: Record<HeatMetric, number[]> = {
  risk: [0, 0.07, 1, 0.25, 2, 0.5, 3, 0.75, 4, 1],
  wind: [0, 0.05, 25, 0.25, 35, 0.5, 45, 0.75, 55, 1],
  rain: [0, 0.05, 0.1, 0.25, 0.25, 0.5, 0.5, 0.75, 1.0, 1],
  snow: [0, 0.05, 0.5, 0.25, 1.0, 0.5, 2.0, 0.75, 3.0, 1],
};

export const heatKey = (metric: HeatMetric, hour: number) => `${metric}${hour}`;

export function heatWeight(metric: HeatMetric, hour: number): ExpressionSpecification {
  return [
    "interpolate",
    ["linear"],
    ["coalesce", ["get", heatKey(metric, hour)], 0],
    ...STOPS[metric],
  ] as ExpressionSpecification;
}

/** Points carry every hour of every metric, so the slider only swaps a paint expression. */
export function heatmapGeoJSON(h: Heatmap): FC {
  const metrics = Object.keys(h.metrics) as HeatMetric[];
  return fc(
    h.points.map((p, i) => {
      const props: Record<string, number | null> = {};
      for (const m of metrics) {
        const rows = h.metrics[m];
        for (let hour = 0; hour < rows.length; hour++) props[heatKey(m, hour)] = rows[hour]![i] ?? null;
      }
      return { type: "Feature", properties: props, geometry: { type: "Point", coordinates: p } };
    }),
  );
}

/** Median nearest-neighbour spacing of the grid, in miles (sampled). */
export function gridSpacingMiles(points: [number, number][]): number {
  if (points.length < 2) return 10;
  const lat0 = points[0]![1];
  const kx = 69 * Math.cos((lat0 * Math.PI) / 180);
  const sample = points.filter((_, i) => i % Math.ceil(points.length / 25) === 0);
  const nn = sample.map(([x, y]) => {
    let best = Infinity;
    for (const [x2, y2] of points) {
      const d = Math.hypot((x2 - x) * kx, (y2 - y) * 69);
      if (d > 0 && d < best) best = d;
    }
    return best;
  });
  nn.sort((a, b) => a - b);
  return nn[Math.floor(nn.length / 2)]!;
}

/** Kernel radius ≈ 1.6× grid spacing at every zoom, so the field stays continuous. */
export function heatRadius(spacingMiles: number, lat: number): ExpressionSpecification {
  const pxPerMileZ0 = 512 / (24901 * Math.cos((lat * Math.PI) / 180));
  const r0 = spacingMiles * 1.6 * pxPerMileZ0;
  return ["interpolate", ["exponential", 2], ["zoom"], 0, r0, 14, r0 * 2 ** 14];
}

const rgba = (hex: string, a: number) => {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
};

export const HEAT_LAYER: HeatmapLayerSpecification = {
  id: "heat",
  type: "heatmap",
  source: "heat",
  paint: {
    "heatmap-weight": heatWeight("risk", 0),
    "heatmap-intensity": 0.75,
    "heatmap-opacity": 0.7,
    "heatmap-color": [
      "interpolate",
      ["linear"],
      ["heatmap-density"],
      0,
      "rgba(0,0,0,0)",
      0.03,
      rgba(RISK_COLOR.LOW, 0.15),
      0.12,
      rgba(RISK_COLOR.LOW, 0.45),
      0.25,
      rgba(RISK_COLOR.MODERATE, 0.75),
      0.5,
      rgba(RISK_COLOR.HIGH, 0.85),
      0.75,
      rgba(RISK_COLOR.SEVERE, 0.9),
      1,
      rgba(RISK_COLOR.NO_TRAVEL, 0.95),
    ],
  },
};

