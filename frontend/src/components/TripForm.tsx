import { useState, type FormEvent } from "react";
import type { Place, PlanRequest } from "../api/schema";
import { defaultDeparture, toLocalInputValue } from "../lib/format";
import { PlaceInput } from "./PlaceInput";

const EXAMPLES: { name: string; origin: Place; destination: Place; weight: number }[] = [
  {
    name: "Denver → Salt Lake City",
    origin: { label: "Denver, CO, USA", lat: 39.73915, lon: -104.9847 },
    destination: { label: "Salt Lake City, UT, USA", lat: 40.76078, lon: -111.89105 },
    weight: 42_000,
  },
  {
    name: "Chicago → Minneapolis",
    origin: { label: "Chicago, IL, USA", lat: 41.85003, lon: -87.65005 },
    destination: { label: "Minneapolis, MN, USA", lat: 44.97997, lon: -93.26384 },
    weight: 35_000,
  },
  {
    name: "Dallas → Albuquerque",
    origin: { label: "Dallas, TX, USA", lat: 32.78306, lon: -96.80667 },
    destination: { label: "Albuquerque, NM, USA", lat: 35.08449, lon: -106.65114 },
    weight: 28_000,
  },
];

const INTERVALS = [10, 25, 50] as const;
type Interval = (typeof INTERVALS)[number];

interface Props {
  onSubmit: (req: PlanRequest) => void;
  pending: boolean;
  hasPlan: boolean;
  fieldErrors: Record<string, string>;
}

export function TripForm({ onSubmit, pending, hasPlan, fieldErrors }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null);
  const [destination, setDestination] = useState<Place | null>(null);
  const [departure, setDeparture] = useState(() => toLocalInputValue(defaultDeparture()));
  const [weight, setWeight] = useState("40000");
  const [interval, setInterval] = useState<Interval>(25);
  const [errors, setErrors] = useState<Record<string, string>>({});

  const build = (over: Partial<{ interval: Interval; origin: Place; destination: Place; weight: string }> = {}) => {
    const o = over.origin ?? origin;
    const d = over.destination ?? destination;
    const w = Number(over.weight ?? weight);
    const dep = new Date(departure);
    const e: Record<string, string> = {};
    if (!o) e.origin = "Choose an origin from the list.";
    if (!d) e.destination = "Choose a destination from the list.";
    if (o && d && o.lat === d.lat && o.lon === d.lon) e.destination = "Destination must differ from origin.";
    if (Number.isNaN(dep.getTime())) e.departure_at = "Enter a departure date and time.";
    if (!Number.isFinite(w) || w < 1 || w > 80_000) e.load_weight_lb = "Enter a load between 1 and 80,000 lb.";
    setErrors(e);
    if (Object.keys(e).length) return null;
    return {
      origin: o!,
      destination: d!,
      departure_at: dep.toISOString(),
      load_weight_lb: w,
      interval_miles: over.interval ?? interval,
    } satisfies PlanRequest;
  };

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    const req = build();
    if (req) onSubmit(req);
  };

  const err = (k: string) => errors[k] ?? fieldErrors[k] ?? fieldErrors[`${k}.non_field_errors`];

  return (
    <form onSubmit={submit} noValidate className="space-y-3">
      <PlaceInput
        label="Origin"
        value={origin}
        onChange={setOrigin}
        placeholder="City, e.g. Denver, CO"
        error={err("origin")}
      />
      <PlaceInput
        label="Destination"
        value={destination}
        onChange={setDestination}
        placeholder="City, e.g. Salt Lake City"
        error={err("destination")}
      />
      <div className="grid grid-cols-[minmax(0,1fr)_7.5rem] gap-3">
        <div>
          <label htmlFor="departure" className="field-label">
            Departure
          </label>
          <input
            id="departure"
            type="datetime-local"
            className="field"
            value={departure}
            onChange={(e) => setDeparture(e.target.value)}
            aria-invalid={!!err("departure_at")}
          />
        </div>
        <div>
          <label htmlFor="weight" className="field-label">
            Load (lb)
          </label>
          <input
            id="weight"
            type="number"
            inputMode="numeric"
            min={1}
            max={80000}
            step={500}
            className="field tabular-nums"
            value={weight}
            onChange={(e) => setWeight(e.target.value)}
            aria-invalid={!!err("load_weight_lb")}
            aria-describedby="weight-hint"
          />
        </div>
      </div>
      {(err("departure_at") || err("load_weight_lb")) && (
        <p className="field-error">{err("departure_at") ?? err("load_weight_lb")}</p>
      )}
      <p id="weight-hint" className="text-xs text-slate-500">
        Heavier loads face stricter wind rules above 30,000 and 40,000 lb.
      </p>

      <fieldset>
        <legend className="field-label">Weather checkpoint every</legend>
        <div className="segmented" role="radiogroup" aria-describedby="interval-hint">
          {INTERVALS.map((n) => (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={interval === n}
              onClick={() => {
                setInterval(n);
                // Re-plan straight away when results are already showing.
                if (hasPlan && n !== interval) {
                  const req = build({ interval: n });
                  if (req) onSubmit(req);
                }
              }}
            >
              {n} mi
            </button>
          ))}
        </div>
        <p id="interval-hint" className="mt-1.5 text-xs text-slate-500">
          Wider spacing is faster but can miss short hazards between checkpoints.
        </p>
      </fieldset>

      <button type="submit" className="btn-primary w-full" disabled={pending}>
        {pending ? "Planning routes…" : hasPlan ? "Update routes" : "Plan routes"}
      </button>

      <div className="pt-1">
        <p className="mb-1.5 text-xs font-medium text-slate-500">Or try an example</p>
        <div className="flex flex-wrap gap-1.5">
          {EXAMPLES.map((ex) => (
            <button
              key={ex.name}
              type="button"
              className="chip"
              disabled={pending}
              onClick={() => {
                setOrigin(ex.origin);
                setDestination(ex.destination);
                setWeight(String(ex.weight));
                const req = build({
                  origin: ex.origin,
                  destination: ex.destination,
                  weight: String(ex.weight),
                });
                if (req) onSubmit(req);
              }}
            >
              {ex.name}
            </button>
          ))}
        </div>
      </div>
    </form>
  );
}
