import { z } from "zod";

/** Response shapes are validated at the boundary so the UI can trust them. */

export const RiskLevelSchema = z.enum(["LOW", "MODERATE", "HIGH", "SEVERE", "NO_TRAVEL"]);
export type RiskLevel = z.infer<typeof RiskLevelSchema>;

const LonLat = z.tuple([z.number(), z.number()]);

export const PlaceSchema = z.object({ label: z.string(), lat: z.number(), lon: z.number() });
export type Place = z.infer<typeof PlaceSchema>;

export const CheckpointSchema = z.object({
  mile: z.number(),
  lat: z.number(),
  lon: z.number(),
  eta: z.string(),
  weather: z
    .object({
      wind_mph: z.number(),
      gust_mph: z.number(),
      rain_in_hr: z.number(),
      snow_in_hr: z.number(),
    })
    .nullable(),
  level: RiskLevelSchema.nullable(),
  driver: z.string().nullable(),
  explanation: z.string(),
  factors: z.record(z.string(), RiskLevelSchema).nullable(),
  load_rule_applied: z.boolean(),
});
export type Checkpoint = z.infer<typeof CheckpointSchema>;

export const RouteSchema = z.object({
  id: z.string(),
  source: z.string(),
  distance_miles: z.number(),
  duration_s: z.number(),
  arrival_at: z.string(),
  polyline: z.array(LonLat),
  polyline_miles: z.array(z.number()),
  segments: z.array(
    z.object({
      level: RiskLevelSchema.nullable(),
      mile_start: z.number(),
      mile_end: z.number(),
      coordinates: z.array(LonLat),
    }),
  ),
  checkpoints: z.array(CheckpointSchema),
  summary: z.object({
    rank: z.number(),
    miles_by_level: z.record(RiskLevelSchema, z.number()),
    no_data_miles: z.number(),
    avg_risk: z.number(),
    max_level: RiskLevelSchema.nullable(),
  }),
});
export type Route = z.infer<typeof RouteSchema>;

export const PlanSchema = z.object({
  trip_id: z.string(),
  provider: z.string(),
  origin: PlaceSchema,
  destination: PlaceSchema,
  departure_at: z.string(),
  load_weight_lb: z.number(),
  interval_miles: z.number(),
  recommended_route_id: z.string(),
  recommendation_reason: z.string(),
  no_safe_route: z.boolean(),
  warnings: z.array(z.string()),
  routes: z.array(RouteSchema),
});
export type Plan = z.infer<typeof PlanSchema>;

const Row = z.array(z.number().nullable());
export const HeatmapSchema = z.object({
  hours: z.array(z.number()),
  points: z.array(LonLat),
  metrics: z.object({
    risk: z.array(Row),
    wind: z.array(Row),
    rain: z.array(Row),
    snow: z.array(Row),
  }),
});
export type Heatmap = z.infer<typeof HeatmapSchema>;
export type HeatMetric = keyof Heatmap["metrics"];

export const GeocodeSchema = z.object({ results: z.array(PlaceSchema) });

export interface PlanRequest {
  origin: Place;
  destination: Place;
  departure_at: string;
  load_weight_lb: number;
  interval_miles: 10 | 25 | 50;
}
