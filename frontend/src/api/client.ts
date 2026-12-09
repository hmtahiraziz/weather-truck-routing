import type { z } from "zod";
import {
  GeocodeSchema,
  HeatmapSchema,
  PlanSchema,
  type Heatmap,
  type Place,
  type Plan,
  type PlanRequest,
} from "./schema";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly fields: Record<string, string> = {},
  ) {
    super(message);
  }
}

/** Turn DRF error bodies ({detail} or {field: [msg]}) into one readable message. */
function errorFrom(status: number, body: unknown): ApiError {
  if (body && typeof body === "object") {
    const b = body as Record<string, unknown>;
    if (typeof b.detail === "string") return new ApiError(b.detail, status);
    const fields: Record<string, string> = {};
    const flatten = (prefix: string, v: unknown) => {
      if (Array.isArray(v)) fields[prefix] = String(v[0]);
      else if (v && typeof v === "object")
        for (const [k, inner] of Object.entries(v)) flatten(prefix ? `${prefix}.${k}` : k, inner);
      else if (v != null) fields[prefix] = String(v);
    };
    flatten("", b);
    const first = Object.values(fields)[0];
    if (first) return new ApiError(first, status, fields);
  }
  if (status === 429) return new ApiError("Too many requests. Wait a minute and try again.", status);
  return new ApiError(`Something went wrong (HTTP ${status}). Please try again.`, status);
}

async function request<T>(schema: z.ZodType<T>, url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection.", 0);
  }
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) throw errorFrom(res.status, body);
  return schema.parse(body);
}

export const api = {
  planTrip: (req: PlanRequest, signal?: AbortSignal): Promise<Plan> =>
    request(PlanSchema, "/api/trips/plan", { method: "POST", body: JSON.stringify(req), signal }),

  /** The request carries the route lines, so any backend instance can answer it. */
  heatmap: (plan: Plan, signal?: AbortSignal): Promise<Heatmap> =>
    request(HeatmapSchema, "/api/heatmap", {
      method: "POST",
      body: JSON.stringify({
        routes: plan.routes.map((r) => r.polyline),
        load_weight_lb: plan.load_weight_lb,
      }),
      signal,
    }),

  suggest: async (q: string, signal?: AbortSignal): Promise<Place[]> =>
    (await request(GeocodeSchema, `/api/geocode/suggest?q=${encodeURIComponent(q)}`, { signal })).results,
};
