# Weather-Aware Truck Routing — Implementation Plan

Spotter Full Stack Developer assessment. **Stack: React + Django.**

---

## 0. What is being graded, and what that means for the plan

| Weight | Area | What it means for the work |
|---|---|---|
| **40%** | Routes, weather, risk and recommendation logic | Pure, fully unit-tested domain code. Every boundary in the risk table gets a test. Write the interpretations down. |
| **40%** | UI, map and heatmap smoothness and performance | WebGL map (MapLibre). The slider never triggers a network call or a React re-render of the map. Data is precomputed and sent in compact form. |
| **15%** | Code quality | Clear layers (providers → domain → service → API), typed (TS + Python type hints), linted, CI. |
| **5%** | Docs and walkthrough | README with assumptions, architecture and setup. 5–10 min Loom following a script. |

**Guiding rule from the brief:** *"Prioritize correctness and clarity over extra features."* Each feature beyond the spec is optional and comes after everything below is done and polished.

---

## 1. Requirements checklist (traceability)

Every item maps to a component and a test. Use this list to check the work before submitting.

**Inputs**
- [ ] R1 Origin and destination (geocoded, with autocomplete)
- [ ] R2 Departure date/time
- [ ] R3 Load weight (lb)

**Behaviour**
- [ ] R4 Generate **3 route options** using a routing API
- [ ] R5 Sample weather every **10 / 25 / 50 miles** (user-selectable), using the truck's **ETA at each checkpoint**
- [ ] R6 Classify risk with the **risk table and load rules**
- [ ] R7 Recommend the best route: Severe miles → High miles → avg risk → travel time
- [ ] R8 Map shows **all routes, checkpoints, risk levels, ETAs and route summaries**
- [ ] R9 **Weather heatmap along the trip corridor** with a **0–48 h forecast slider**

**Deliverables**
- [ ] D1 GitHub repo (public or shared, clean history, README)
- [ ] D2 Hosted app (always on, with no cold start, and seeded with example trips)
- [ ] D3 5–10 min Loom walkthrough

---

## 2. Third-party services (decisions)

| Need | Choice | Why | Fallback |
|---|---|---|---|
| Routing | **HERE Routing API v8** (`transportMode=truck`) | Truck-aware (accepts `truck[grossWeight]`), departure-time aware, returns `alternatives`, and `spans=length,duration` gives per-segment durations for accurate ETAs. Free tier is enough. | OSRM / OpenRouteService behind the same `RoutingProvider` interface. Note that ORS public alternatives are limited to short distances, so it is not suited to long-haul trips. |
| Geocoding / autocomplete | **HERE Autosuggest + Geocode** | Same key as routing. Allowed for autocomplete, unlike Nominatim. | Photon (Komoot) |
| Weather | **Open-Meteo Forecast API** | Free, no key, hourly data up to 16 days, **many coordinates per request**, native `mph` and `inch` units. Variables: `wind_speed_10m`, `wind_gusts_10m`, `rain`, `showers`, `snowfall`, `precipitation`, `weather_code`. | NOAA/NWS (US only, slower and per-point) |
| Basemap tiles | **OpenFreeMap** or MapTiler free vector style | Free vector tiles that work with MapLibre | Carto basemaps |

All keys stay **on the backend** and go through Django, never into the browser bundle (apart from the tile-style URL if needed).

**Getting 3 routes every time:** request `alternatives=2`. If the provider returns fewer than 3 distinct routes (this happens on some origin/destination pairs), build extra candidates by routing **via a waypoint** placed at the route midpoint, offset perpendicular by ±15–25% of the straight-line distance. Drop near-duplicates: if more than 85% of a candidate's length overlaps an existing route, discard it. If 3 distinct routes still cannot be found, return what exists and show a clear "Only N distinct routes exist" note. Never return the same route twice.

---

## 3. Domain rules: exact interpretations (put these in the README)

The table has overlapping endpoints (e.g. rain `0.10–0.25` and `0.25–0.50`). Use **half-open intervals, lower bound inclusive**. "No Travel" uses `≥` for wind and `>` for rain and snow, exactly as written.

### 3.1 Risk levels (ordinal)
`LOW=0, MODERATE=1, HIGH=2, SEVERE=3, NO_TRAVEL=4`

### 3.2 Condition thresholds
| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | `< 25` | `[25, 35)` | `[35, 45)` | `[45, 55)` | `≥ 55` |
| Rain (in/hr) | `< 0.10` | `[0.10, 0.25)` | `[0.25, 0.50)` | `[0.50, 1.00]` | `> 1.00` |
| Snow (in/hr) | `< 0.5` | `[0.5, 1.0)` | `[1.0, 2.0)` | `[2.0, 3.0]` | `> 3.0` |

Keep these as **one declarative config table** in `risk_rules.py`, not as scattered `if` statements. The UI legend is generated from the same table, served through `/api/rules`, so the two can never drift apart.

### 3.3 Load rules (these only raise the level, never lower it)
- Wind `≥ 55` → NO_TRAVEL for any load (already covered by the table)
- Wind `[45, 55)` **and** weight `> 30,000 lb` → NO_TRAVEL
- Wind `[35, 45)` **and** weight `> 40,000 lb` → SEVERE

### 3.4 Checkpoint risk
`risk = max(wind_level_after_load_rules, rain_level, snow_level)`

Also record **which factor drove the level**, e.g. `"Wind 41 mph + 42,000 lb load → Severe (load rule)"`. This feeds the popup text and the explanation of the recommendation.

### 3.5 Weather variable choices
- **Wind:** sustained `wind_speed_10m` in mph decides the classification. Gusts are shown for information only. *(State this assumption. Make it a one-line setting `WIND_METRIC = "sustained" | "gust"`.)*
- **Rain rate:** `rain + showers` (hourly sum, in inches, which equals in/hr). This keeps snow's water content out of the rain number.
- **Snow rate:** `snowfall` per hour, converted to inches. Open-Meteo reports snowfall in cm and does not always follow `precipitation_unit`, so **read `hourly_units` from the response and convert based on it**. Add a unit test for this conversion.
- **Time:** **linear interpolation** between the two hourly values around the checkpoint ETA, instead of rounding to the nearest hour.

### 3.6 Checkpoints and ETA
- Cumulative distance along the route polyline, using haversine in miles.
- Checkpoints at `0, N, 2N, …` miles **plus the destination**, where N ∈ {10, 25, 50}. Each point is interpolated exactly along the polyline.
- **ETA** = departure time + elapsed time at that distance. Elapsed time comes from piecewise-linear interpolation over the provider's cumulative `(distance, duration)` spans. Do not use an average speed. Using real spans means slow city sections and fast highway sections are both handled correctly.
- Work in **UTC** everywhere on the backend. The frontend shows times in the user's timezone and notes the zone.
- **Assumption (document it):** driving is continuous and does not include hours-of-service breaks. (HOS breaks are a possible stretch item, see §9.)

### 3.7 Miles per risk level
Each checkpoint covers the **route miles closest to it**: half the gap to the previous checkpoint plus half the gap to the next. The totals then add up exactly to the route length, and the method is easy to explain. *(Alternative, if a more cautious approach is preferred: give each segment the higher risk of its two ends. Pick one and document it.)*

### 3.8 Recommendation
Sort the routes lexicographically by:
1. **No-Travel miles** (fewest). *Extension: the brief does not rank No Travel, but it is strictly worse than Severe, so it must come first. Document this.*
2. **Severe miles** (fewest)
3. **High miles** (fewest)
4. **Average risk**, distance-weighted mean of the 0–4 score (lowest)
5. **Travel time** (shortest)

- Use a small tie tolerance for miles (e.g. 0.5 mi) and for average risk (e.g. 0.01) so that floating-point noise does not decide a tie. Document the values.
- Return a **plain-language reason** that names the deciding criterion, e.g. *"Route B recommended: 0 Severe miles vs 50 on Route A; same High miles; 18 min longer."*
- If **every** route has No-Travel miles, still rank them, but mark the result **"No safe route at this departure time"** and show a warning banner.

---

## 4. Architecture

```
React (Vite + TS) ──► Django REST API ──► Services ──► Providers (HERE, Open-Meteo)
   MapLibre GL                              │
   TanStack Query                           └─► Domain (pure functions: geometry, eta, risk, recommend)
                                            Cache (Redis / DB cache)
```

### 4.1 Backend layout (Django 5 + DRF, Python 3.12)
```
backend/
  config/                 settings (env-driven), urls, wsgi
  routing/                Django app
    api/
      serializers.py      request validation + response shapes
      views.py            thin views: validate → call service → serialize
      urls.py
    domain/               PURE: no I/O, no Django imports, 100% unit-tested
      models.py           dataclasses: LatLon, Route, Checkpoint, WeatherSample, RiskResult, RouteSummary
      geometry.py         haversine, cumulative distances, point_at_distance, corridor grid
      eta.py              distance→elapsed-time interpolation
      risk_rules.py       threshold table + load rules (declarative)
      risk.py             classify_checkpoint(), explain()
      recommend.py        summarize_route(), rank_routes(), reason()
    providers/
      base.py             RoutingProvider / GeocodingProvider / WeatherProvider Protocols
      here.py             HERE routing + geocode (flexible-polyline decode)
      open_meteo.py       batched multi-location hourly fetch, unit normalisation
    services/
      trip_planner.py     orchestration: routes → checkpoints → weather → risk → rank
      heatmap.py          corridor grid → 0–48h series → compact payload
      alternatives.py     via-waypoint fallback + de-duplication
  tests/                  pytest, fixtures/ (recorded provider JSON)
```

### 4.2 API contract
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/geocode/suggest?q=` | Autocomplete (debounced on the client, cached) |
| POST | `/api/trips/plan` | `{origin, destination, departure_at, load_weight_lb, interval_miles}` → routes + checkpoints + summaries + recommendation + `trip_id` |
| GET | `/api/trips/{trip_id}/heatmap?metric=risk` | Corridor grid with 0–48 h values, loaded after the routes so they appear first |
| GET | `/api/rules` | Threshold table, used by the legend and the docs |
| GET | `/api/health` | For hosting health checks |

Example `plan` response (trimmed):
```json
{
  "trip_id": "c1a…",
  "departure_at": "2026-12-10T14:00:00Z",
  "interval_miles": 25,
  "recommended_route_id": "B",
  "recommendation_reason": "Fewest Severe miles (0 vs 50 on A).",
  "routes": [{
    "id": "B",
    "polyline": [[-104.99, 39.74], …],         // simplified for display
    "distance_miles": 521.4,
    "duration_s": 30120,
    "arrival_at": "2026-12-10T22:22:00Z",
    "summary": {"miles_by_level": {"LOW": 410.2, "MODERATE": 61.2, "HIGH": 50.0, "SEVERE": 0, "NO_TRAVEL": 0},
                "avg_risk": 0.31, "max_level": "HIGH", "rank": 1},
    "checkpoints": [{
      "mile": 25, "lat": 39.9, "lon": -105.3, "eta": "2026-12-10T14:31:00Z",
      "weather": {"wind_mph": 37.2, "gust_mph": 51.0, "rain_in_hr": 0.0, "snow_in_hr": 0.6},
      "level": "HIGH", "driver": "wind", "explanation": "Wind 37 mph → High"
    }]
  }]
}
```

### 4.3 Request flow and performance (`/plan`)
1. Validate the request: origin ≠ destination; departure no earlier than ~1 h ago; the latest ETA must fall inside the forecast window (≤ 16 days); weight between 1 and 80,000 lb (US legal gross; allow a little above with a warning).
2. Get the routes: one HERE call, plus up to 2 fallback calls **run in parallel** (`httpx` async or a thread pool).
3. Sample checkpoints for all 3 routes.
4. **Weather in one pass:** collect every checkpoint, **round to a 0.1° grid to dedupe**, then make a few batched Open-Meteo multi-coordinate calls covering the trip's time window.
5. Classify, summarise, rank.
6. Cache the result by `trip_id` (provider responses get their own cache: routes for 1 h, weather by cell and hour for 30 min).
7. Target: **under 2–3 s** for a 1,000-mile trip at a 10-mile interval (about 300 checkpoints).

### 4.4 Heatmap service
- **Corridor:** the union of the 3 route polylines, buffered by about 40 km (Shapely). Fill it with a regular grid, with spacing adapted to trip length so the point count stays in a **budget of about 400–800 points**.
- Fetch 48 hourly values per point from Open-Meteo in batches of about 100 coordinates per request, run in parallel.
- Work out the **risk level per point per hour** with the **same `risk.py` and the trip's load weight**. Also keep the raw wind, rain and snow values so the user can switch metric.
- **Compact payload:** `points: [[lon,lat]…]` and `values: {risk: number[49][P], wind: …}`, rounded, typed and gzip-compressed (Django `GZipMiddleware`). Aim for under 300 KB.
- Hour 0 = **now**, not the departure time. The slider is a forecast slider for 0–48 h. Label it with real clock times.

---

## 5. Frontend plan (React 18 + TypeScript + Vite)

### 5.1 Libraries
- **MapLibre GL JS** via `react-map-gl/maplibre`. WebGL rendering, native heatmap and line layers, free.
- **TanStack Query** for server state (caching, loading and error states). A small **Zustand** store for UI state: selected route, slider hour, metric, interval.
- **Tailwind CSS** plus a few headless primitives (Radix Slider, Popover).
- `date-fns-tz` for time display. `zod` to validate API responses at the boundary.

### 5.2 Layout
```
┌──────────────────────────┬──────────────────────────────────────────┐
│ Trip form                │                                          │
│  Origin  [autocomplete]  │                                          │
│  Destination             │               MAP                        │
│  Departure [datetime]    │   • 3 routes, recommended on top/thicker │
│  Load (lb)               │   • route line coloured by risk segment  │
│  Interval [10|25|50]     │   • checkpoint dots coloured by level    │
│  [Plan route]            │   • heatmap layer (toggle)               │
│                          │   • popup: ETA, wind/gust/rain/snow,     │
│ Route cards (×3)         │     level, reason                        │
│  ★ Recommended + reason  │                                          │
│  distance · time · ETA   ├──────────────────────────────────────────┤
│  stacked bar miles/level │ Forecast  ▶ [=====o-----------] +18h     │
│  max level · avg risk    │ Wed 08:00  · Metric: Risk|Wind|Rain|Snow │
│                          │ Legend (generated from /api/rules)       │
└──────────────────────────┴──────────────────────────────────────────┘
```
- Hovering or clicking a card highlights that route and fits the map to it. Clicking a checkpoint opens a popup.
- "Try an example" buttons with preset trips (e.g. Denver → Salt Lake City, Chicago → Minneapolis in winter) so reviewers see results with one click.
- Loading: show route skeletons first, and render the heatmap when it arrives. Keep errors short and readable, e.g. "Couldn't find a truck route between these places."
- Responsive: the sidebar becomes a bottom sheet on mobile. Colour is never the only signal; level labels are shown as text too (accessibility).

### 5.3 Performance rules (this is 40% of the grade)
1. **The map instance lives in a ref.** Layers and sources are added once. Updates are imperative (`setPaintProperty`, `setFilter`, `source.setData`). Do not re-mount layers in React render.
2. **Slider = paint expression swap, no data upload:** the heatmap GeoJSON carries properties `h0…h48`. On slider change call
   `map.setPaintProperty('heat', 'heatmap-weight', ['get', 'h' + hour])`. No fetch, no `setData`, no React re-render of the map. Updates are throttled with `requestAnimationFrame`.
   *Alternative if the heatmap kernel blurs too much:* render grid cells as a `fill` layer coloured by a `step` expression on `h{hour}`. This is more faithful to discrete risk levels. Choose after a visual test, and mention the trade-off in the Loom.
3. Add a **▶ play** button that animates 0→48 h (about 6 fps) to show that it runs smoothly.
4. Route polylines are **simplified on the backend** (Douglas-Peucker, about 50 m tolerance) for display. Full geometry is used only for sampling.
5. Route risk colouring: one GeoJSON `LineString` feature per checkpoint segment with a `level` property, drawn by one layer with a `match` colour expression, so there are 3 sources rather than hundreds of layers.
6. Memoise derived data (`useMemo`), split code so the map chunk loads lazily, and debounce autocomplete (250 ms).
7. Measure: record a Chrome Performance profile while moving the slider (target 60 fps, no long tasks), and check Lighthouse on the hosted build. Mention the numbers in the README and Loom.

### 5.4 Nice clarity touch (cheap, high value)
On the recommended route, show a **truck marker at its position for the selected slider hour**, interpolated from the ETAs. This connects the forecast slider to the trip: "at +6 h you'll be here, in this weather."

---

## 6. Testing strategy

**Backend (pytest, the most important part for the 40% logic score)**
- `test_risk_rules.py`: **table-driven tests for every boundary** (24.99/25/34.99/35/…/54.99/55; 0.0999/0.10/0.25/0.50/1.00/1.0001; 0.49/0.5/…/3.0/3.01).
- `test_load_rules.py`: 30,000 vs 30,001 lb at 45 mph; 40,000 vs 40,001 lb at 35 and 44.9 mph; check that load rules never lower a level; ≥ 55 mph is No Travel at 0 lb.
- `test_checkpoint_risk.py`: max-of-factors and correct `driver` / `explanation`.
- `test_geometry.py`: point-at-distance accuracy, checkpoint count for 10/25/50, destination always included, short routes (< N miles).
- `test_eta.py`: interpolation across spans with different speeds; monotonic ETAs.
- `test_weather_units.py`: cm→in snowfall, hourly interpolation, missing values.
- `test_recommend.py`: **one test per tie-break level** (identical routes except at criterion k), the No-Travel-first rule, tolerances, and the generated reason text.
- `test_alternatives.py`: dedupe by overlap; fallback triggers when the provider returns fewer than 3 routes.
- `test_api.py`: end-to-end `/plan` with providers mocked (`respx`) from **recorded fixtures**. Validation errors return 400 with field messages.

**Frontend (Vitest + Testing Library):** formatters, API schema parsing, TripForm validation, and the route card rendering its summary. One **Playwright** smoke test: plan an example trip, see 3 cards and the map canvas.

**CI (GitHub Actions):** `ruff` + `ruff format --check`, `mypy` (domain layer strict), `pytest --cov` (aim for ≥ 90% on `domain/`), `eslint`, `tsc --noEmit`, `vitest`, `vite build`.

---

## 7. Hosting and DevOps

- **One Docker image:** a multi-stage build compiles the React app, and Django serves the built files through **WhiteNoise**. One URL, no CORS, a simple deploy. Gunicorn uses async-friendly workers, or httpx with threads.
- **Platform:** Railway or Fly.io (or Render's paid starter). **Avoid free tiers that sleep.** A 50-second cold start the first time a reviewer opens the app makes a poor impression.
- Redis (managed add-on) for caching; the Django DB cache works as a fallback. No data needs to be stored long-term, so SQLite or Postgres only matters for Django internals.
- Settings come from env vars: `HERE_API_KEY`, `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `CACHE_URL`. Provide `.env.example`; never commit secrets.
- DRF throttling (e.g. 30 plans per minute per IP) protects the free API quotas.
- `docker compose up` for one-command local setup.

---

## 8. Documentation and Loom (5%, but it shapes how everything else is judged)

### README.md
1. One-paragraph overview, **live link**, Loom link, screenshot or GIF
2. Quick start (Docker and manual)
3. Architecture diagram and folder map
4. **Assumptions and interpretations**: all of §3 (interval boundaries, sustained vs gust wind, rain = rain + showers, mile attribution, No-Travel ordering, tie tolerances, continuous driving, UTC)
5. Algorithm walk-through: sampling → ETA → weather → risk → ranking
6. Performance notes (how the slider stays at 60 fps, payload sizes, caching, measured numbers)
7. API reference
8. Testing and CI
9. Known limitations and next steps

### Loom script (about 8 min)
| Time | Content |
|---|---|
| 0:00–0:45 | Problem, stack, live URL |
| 0:45–3:00 | **Demo:** example trip → 3 routes → recommended card and reason → checkpoint popups → switch interval 10/25/50 |
| 3:00–4:00 | **Load-rule demo:** same trip at 25,000 lb vs 45,000 lb. Show the recommendation or level changing (choose a windy corridor on recording day; check the forecast beforehand). |
| 4:00–5:00 | Heatmap: drag and play the slider, switch metric, truck marker. Mention the paint-expression technique. |
| 5:00–7:00 | Code tour: `risk_rules.py`, `risk.py`, `recommend.py`, `trip_planner.py`, then a fast run of the tests |
| 7:00–8:00 | Trade-offs, assumptions, what comes next |

---

## 9. Stretch items (only after §1 is fully done)
Ranked by value to the grade:
1. **"Best departure time"** hint: when the recommended route has High/Severe or No-Travel miles, re-run the scoring at +2/+4/+6 h (weather data is already cached) and suggest a safer departure time.
2. **HOS-aware ETA** (11 h driving, 30 min break after 8 h, 10 h off-duty), behind a toggle. Relevant to Spotter's domain, but it must not complicate the default path.
3. **Labelled demo weather scenario** ("Simulated storm") using fixture data, so the load rules can be shown on calm days. The UI must label it clearly as simulated.
4. Shareable trip URL (query params).
5. Elevation or mountain-pass flags.

---

## 10. Schedule (about 5 focused days)

| Day | Work | Exit criteria |
|---|---|---|
| **1** | Repo skeleton (monorepo `backend/` + `frontend/`), Docker, CI, settings. **Domain layer:** risk rules, load rules, checkpoint risk, geometry, ETA, recommendation, with all unit tests. | `pytest` green, boundaries covered |
| **2** | Providers: HERE routing and geocode (flexible polyline), Open-Meteo batch and units; alternatives fallback; `trip_planner`; `/plan`, `/geocode`, `/rules` endpoints; recorded fixtures; caching | Real trip returns 3 routes with correct JSON in < 3 s |
| **3** | Frontend: form with autocomplete, map, 3 routes coloured by risk segments, checkpoint markers and popups, route cards with stacked bars and recommendation reason | Full happy path in browser |
| **4** | Heatmap service and endpoint; heatmap layer; slider with paint-expression swap; play button; metric switch; truck marker; perf profiling; loading and error states; mobile layout | 60 fps slider, profile captured |
| **5** | Deploy (always-on), example presets, README with assumptions, Playwright smoke test, polish, edge cases (§11), record the Loom, final check against §1 | All deliverables submitted |

---

## 11. Edge cases to handle explicitly
- Origin equals destination, or an unroutable pair (ocean, different continent) → 400 with a clear message
- Departure in the past, or ETA beyond the forecast horizon → validation error explaining the limit
- Route shorter than the interval → checkpoints at origin and destination only
- Provider timeout or 5xx → retry once with backoff, then a readable error; the cache still serves recent results
- Open-Meteo missing values (`null`) → mark the checkpoint "No data", leave it out of the average, and flag it in the UI (do not silently treat it as Low)
- Very long routes (2,800 mi at 10 mi ≈ 840 checkpoints) → dedupe and batching keep this to a few weather calls
- Fewer than 3 distinct routes available → show the ones found, with a note
- All routes include No Travel → rank them anyway and show a "No safe route at this time" banner

---

## 12. Final pre-submission checklist
- [ ] Every R1–R9 and D1–D3 item verified on the **hosted** app
- [ ] Risk boundary tests present and passing in CI
- [ ] Load-rule effect shown in the Loom
- [ ] Slider profiled at about 60 fps; numbers in the README
- [ ] README assumptions section matches the code (`risk_rules.py`)
- [ ] No secrets in the repo; `.env.example` present
- [ ] App opened from a cold browser and incognito session; loads with no cold start
- [ ] Loom 5–10 min, linked in the README
