# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the safest route by weather, load weight and travel time. You enter an origin, a destination, a departure time and a load. The app then:

- gets **3 route options**
- checks the **forecast weather every 10, 25 or 50 miles at the time the truck will actually be there**
- classifies each checkpoint with the brief's **risk table and load rules**
- **recommends** a route and explains why

Everything is shown on a map, with a **weather heatmap over the trip corridor** and a **0–48 hour forecast slider**.

- **Live app:** _add URL after deploy_
- **Walkthrough (Loom):** _add link_

---

## Quick start

**Docker (single container, serves API and UI):**

```bash
cp .env.example .env
docker compose up --build
```

Open http://localhost:8000.

**Local development:**

```bash
# API on :8000
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
DJANGO_DEBUG=1 .venv/bin/python manage.py runserver
```

```bash
# UI on :5173 (proxies /api to :8000)
cd frontend
npm install
npm run dev
```

No API keys are needed to run it. Set `HERE_API_KEY` to switch routing to HERE's truck profile (see [Services](#services)).

## Tests and checks

```bash
cd backend && .venv/bin/pytest -q && .venv/bin/ruff check . && .venv/bin/mypy
```

```bash
cd frontend && npm test && npm run lint && npm run typecheck
```

There are 110 backend tests and 14 frontend tests. CI (`.github/workflows/ci.yml`) runs all of them plus a production build.

---

## How it works

```
React (Vite, TS, MapLibre GL)
   │  POST /api/trips/plan            POST /api/heatmap
   ▼
Django REST API ── views (thin) ── presenters (JSON shape)
   │
   ├─ services/   trip_planner · heatmap · alternatives        (orchestration)
   ├─ domain/     geometry · checkpoints · weather · risk_rules · risk · recommend
   │              (pure functions, no I/O, mypy --strict)
   └─ providers/  HERE / OSRM routing · Open-Meteo weather · Open-Meteo geocoding
```

1. **Routes.** The routing provider returns its route plus any alternatives. If there are fewer than 3 distinct routes, extra candidates are built by forcing a route through side waypoints. Candidates are rejected if they are:
   - near-duplicates (more than 85% of their length shared with an existing route)
   - detours longer than 1.5× the shortest route
   - routes that drive down a dead-end spur and back

   Routes are cached, so changing the checkpoint interval does not re-route.
2. **Checkpoints and ETAs.** Checkpoints sit at exactly 0, N, 2N … miles along the polyline (N = 10, 25 or 50), always including the destination. Each ETA is the departure time plus the elapsed time at that distance. The elapsed time is interpolated from the provider's **own per-segment timings**, not an average speed, so slow city stretches and fast interstate stretches are both reflected.
3. **Weather.** All checkpoints on all routes go to Open-Meteo in **one batched pass**. Points are snapped to a 0.05° grid (~3.5 mi, the forecast model's resolution), so shared road between routes is fetched once. Each value is **linearly interpolated between the two forecast hours** around the checkpoint's ETA.
4. **Risk.** See the rules below.
5. **Ranking.** Routes are ranked lexicographically. The UI states the criterion that decided each comparison, e.g. *"vs Route A: fewer Severe miles (0 vs 25)"*.
6. **Heatmap.** The browser sends the 3 route lines and the load to `POST /api/heatmap`. A regular grid covers the corridor within 30 mi of any route, with spacing adapted to stay under about 320 points. The full 49-hour forecast for every point is computed once (risk, using the trip's load, plus raw wind, rain and snow) and sent in compact column form. The request carries everything it needs, so the server keeps **no per-trip state** and any instance (including a serverless function) can answer it.

## Assumptions and interpretations

| Topic | Decision |
|---|---|
| Overlapping table endpoints (e.g. rain 0.10–0.25 / 0.25–0.50) | Bands are **half-open, lower bound inclusive**. "No Travel" follows the table literally: wind **≥ 55**, rain **> 1.00**, snow **> 3.0**. So rain of exactly 1.00 in/hr is Severe. |
| Load rules | Applied to wind only, and they can **only raise** a level. 45–54 mph with **> 30,000 lb** → No Travel; 35–44 mph with **> 40,000 lb** → Severe. Exactly 30,000 or 40,000 lb does not trigger them. |
| Checkpoint risk | The **worst** of wind (after load rules), rain and snow. The UI shows which factor drove it. |
| Wind metric | **Sustained** 10 m wind decides the level; gusts are shown for information. Set `WIND_METRIC=gust` to classify on gusts instead. |
| Rain rate | `rain + showers` (liquid, in/hr). The water content of snow is not counted as rain. |
| Snow rate | Hourly `snowfall`, converted using the units the API reports (it may return cm). |
| Miles per level | Each checkpoint covers the road **closer to it than to its neighbours**, so the miles add up exactly to the route length. |
| Checkpoint spacing | Weather is sampled **only at the checkpoints**, as the brief specifies. A hazard shorter than the interval can fall between two checkpoints and be missed. Coarser spacing also stretches whatever a checkpoint sees over more road. Results, and the recommendation, can therefore differ between 10, 25 and 50 mi. Example: a ~20-mile windy stretch west of Denver shows as Severe at 10 mi but falls between the mile-0 and mile-50 checkpoints at 50 mi. 10 mi is the most accurate; 50 mi uses the fewest weather calls. The UI says so under the interval picker. |
| Ranking order | **No-Travel miles** → Severe miles → High miles → average risk → travel time. The brief does not rank No Travel, but it is strictly worse than Severe, so it comes first. |
| Ties | Differences under 0.5 mi, 0.01 average risk or 60 s count as ties, so floating-point noise never decides. |
| Average risk | Distance-weighted mean of the 0–4 score (Low = 0 … No Travel = 4). |
| Missing weather | Shown as **No data**. It is never treated as Low and is left out of the average. |
| No safe route | If every route has No-Travel miles, the best one is still ranked, and a "No safe route at this departure time" banner is shown. |
| Driving time | Continuous driving with no hours-of-service breaks. With OSRM (car profile), no segment may be driven faster than **65 mph**. |
| Times | All UTC on the server. Shown in the viewer's time zone. Heatmap hour 0 is the current hour. |
| Forecast window | Departure from 1 hour ago up to 15 days ahead, and arrival within the 15-day forecast. |

## Services

| Need | Default (no key) | Optional |
|---|---|---|
| Routing | Public OSRM server, car profile with a truck speed cap | **HERE Routing v8, truck mode**: set `HERE_API_KEY`. It sends gross weight and departure time and uses HERE's per-span durations. |
| Weather | Open-Meteo Forecast API (batched multi-location) | — |
| Geocoding | Open-Meteo Geocoding (city search; "Portland, ME" style qualifiers supported) | — |
| Basemap | OpenFreeMap vector tiles | — |

Keys stay on the server. httpx request logging is silenced so keys never reach the logs.

## Map and heatmap performance

The map is driven **imperatively**:
- MapLibre sources and layers are created once and updated with `setData` / `setPaintProperty`.
- Selection, hover, slider hour and metric live in a small zustand store. The map applies changes through store subscriptions, so the slider **never re-renders the React map tree**.

**The slider is a paint-expression swap.** Each heatmap point carries every hour of every metric as properties (`risk0…risk48`, `wind0…`). Moving the slider only changes `heatmap-weight` to read a different property: no network request and no re-upload of data. Measured in the browser, one slider update takes **~2.6 ms median (3.5 ms max)**, and no long tasks were recorded.

Other details:
- **One colour scale for all metrics.** Wind, rain and snow are mapped so that the Moderate, High, Severe and No Travel thresholds line up with the same colour stops as the risk levels.
- **Heatmap radius** scales with zoom from the measured grid spacing, so the field stays continuous at every zoom level.
- **Payload sizes:**
  - Route polylines are simplified (Douglas–Peucker, ~50 m) for display only; sampling uses the full geometry.
  - Responses are gzip-compressed. A plan response is about 25 KB gzipped.
  - The heatmap is fetched after the routes, so the routes appear first.
- **Lazy loading.** The map library is code-split and lazy-loaded, so the form renders first.
- **Measured speed.** A live Denver → Salt Lake City plan (3 routes, 25-mile interval) takes about 2.5 s on the first call. Re-planning with a different interval takes about 0.5 s because routes are cached.

## API

| Method | Path | Notes |
|---|---|---|
| `POST` | `/api/trips/plan` | `{origin:{label,lat,lon}, destination, departure_at (ISO), load_weight_lb (1–80,000), interval_miles (10/25/50)}` |
| `POST` | `/api/heatmap` | `{routes: [[[lon,lat],…]] (1–3 lines), load_weight_lb}` → `{hours[49], points[[lon,lat]], metrics:{risk,wind,rain,snow}[hour][point]}` |
| `GET` | `/api/geocode/suggest?q=` | Place autocomplete |
| `GET` | `/api/rules` | The risk table and load rules as data |
| `GET` | `/api/health` | Health check |

Errors:
- `400`: validation, with per-field messages
- `422`: no route between the places
- `503`: an upstream service failed, with a readable message

## Deploying

The `Dockerfile` builds the React app and serves it from Django through WhiteNoise: one image, one URL, no CORS. `render.yaml` is a ready Render blueprint (web service plus Redis).

Use an **always-on** instance. Free tiers that sleep make the first visit take about 50 s.

Required environment variables: `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`. See `.env.example` for the full list.

**Vercel:** the repo also deploys as a Vercel multi-service project, with the Django backend at `/api` and the Vite frontend at `/`. The API is stateless, so serverless instances don't need a shared cache. Set `ALLOWED_HOSTS=.vercel.app` (plus any custom domain) and `DJANGO_SECRET_KEY` on the backend service.

## Limitations and next steps

- **Weather API quota.** The free Open-Meteo tier counts each location in a batch. Snapping and caching keep a plan plus heatmap to a few hundred location-calls. Heavy use would need the commercial tier.
- **Distinct alternatives.** Some origin/destination pairs have only two genuinely different corridors. The third option may then share a lot of road with another one (the UI labels it "alternative via waypoint").
- **Next steps:**
  - cross-check every trip at 10 mi in the background and warn when a coarser interval missed a hazard (e.g. "checking every 10 mi finds 20 Severe miles this interval missed")
  - suggest a safer departure time by re-scoring at +2, +4 and +6 h (the weather is already cached)
  - optional hours-of-service breaks in ETAs
  - a clearly labelled simulated-storm scenario, to demonstrate the load rules on calm days

The original implementation plan is in [docs/PLAN.md](docs/PLAN.md).
