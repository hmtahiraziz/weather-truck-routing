import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource, MapLayerMouseEvent } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
// MapLibre resolves its worker relative to its own module, which bundlers move;
// point it at the worker file explicitly so dev and production builds both work.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useRef, useState } from "react";
import type { Heatmap, HeatMetric, Plan } from "../api/schema";
import { truckAt } from "../lib/trip";
import { useUi } from "../store";
import {
  checkpointsGeoJSON,
  EMPTY,
  emphasis,
  gridSpacingMiles,
  HEAT_LAYER,
  heatmapGeoJSON,
  heatRadius,
  heatWeight,
  ROUTE_LAYERS,
  routeLabelsGeoJSON,
  routeLinesGeoJSON,
  routeSegmentsGeoJSON,
} from "./layers";
import { checkpointPopup } from "./popup";

maplibregl.setWorkerUrl(workerUrl);

const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
const US_CENTER: [number, number] = [-98.5, 39.5];

function pin(kind: "origin" | "destination"): HTMLElement {
  const el = document.createElement("div");
  el.className = `pin pin-${kind}`;
  el.setAttribute("aria-label", kind === "origin" ? "Origin" : "Destination");
  return el;
}

function truckEl(): HTMLElement {
  const el = document.createElement("div");
  el.className = "truck-marker";
  el.innerHTML = `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M2 6h12v9H2zM14 9h4l3 3v3h-7z" fill="currentColor"/><circle cx="6" cy="17" r="2" fill="currentColor"/><circle cx="17" cy="17" r="2" fill="currentColor"/></svg>`;
  return el;
}

interface Props {
  plan: Plan | undefined;
  heatmap: Heatmap | undefined;
}

/**
 * The map is driven imperatively: layers are created once and updated with
 * setData / setPaintProperty. Store changes (selection, slider hour, metric)
 * are applied through zustand subscriptions, so they never re-render React.
 */
export function MapView({ plan, heatmap }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);

  // Create the map once.
  useEffect(() => {
    if (!container.current) return;
    const map = new maplibregl.Map({
      container: container.current,
      style: STYLE_URL,
      center: US_CENTER,
      zoom: 3.6,
      attributionControl: { compact: true },
      fadeDuration: 0,
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "imperial" }), "top-left");
    map.on("error", (e) => {
      if (!map.isStyleLoaded() && String(e.error?.message ?? "").includes("style")) setFailed(true);
    });
    map.on("load", () => {
      map.addSource("heat", { type: "geojson", data: EMPTY });
      for (const id of ["route-lines", "route-segs", "checkpoints", "route-labels"])
        map.addSource(id, { type: "geojson", data: EMPTY });
      // Heatmap sits under the road labels of the basemap; routes on top of everything.
      const firstSymbol = map.getStyle().layers.find((l) => l.type === "symbol")?.id;
      map.addLayer(HEAT_LAYER, firstSymbol);
      for (const layer of ROUTE_LAYERS) map.addLayer(layer);

      const { selectRoute, hoverRoute, focusCheckpoint } = useUi.getState();
      map.on("click", "route-hit", (e: MapLayerMouseEvent) => {
        const id = e.features?.[0]?.properties?.routeId as string | undefined;
        if (id && !map.queryRenderedFeatures(e.point, { layers: ["checkpoints"] }).length) selectRoute(id);
      });
      map.on("mousemove", "route-hit", (e: MapLayerMouseEvent) => {
        map.getCanvas().style.cursor = "pointer";
        const id = (e.features?.[0]?.properties?.routeId as string | undefined) ?? null;
        if (useUi.getState().hoveredRouteId !== id) hoverRoute(id);
      });
      map.on("mouseleave", "route-hit", () => {
        map.getCanvas().style.cursor = "";
        hoverRoute(null);
      });
      map.on("click", "checkpoints", (e: MapLayerMouseEvent) => {
        const p = e.features?.[0]?.properties;
        if (p) focusCheckpoint(p.routeId as string, Number(p.index));
      });
      map.on("mouseenter", "checkpoints", () => (map.getCanvas().style.cursor = "pointer"));
      map.on("mouseleave", "checkpoints", () => (map.getCanvas().style.cursor = ""));
      setReady(true);
    });
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Routes, checkpoints, origin/destination: whenever a new plan arrives.
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    const set = (id: string, data: GeoJSON.FeatureCollection) =>
      (map.getSource(id) as GeoJSONSource).setData(data);
    if (!plan) {
      for (const id of ["route-lines", "route-segs", "checkpoints", "route-labels"]) set(id, EMPTY);
      return;
    }
    set("route-lines", routeLinesGeoJSON(plan));
    set("route-segs", routeSegmentsGeoJSON(plan));
    set("checkpoints", checkpointsGeoJSON(plan));
    set("route-labels", routeLabelsGeoJSON(plan));

    const markers = [
      new maplibregl.Marker({ element: pin("origin") }).setLngLat([plan.origin.lon, plan.origin.lat]),
      new maplibregl.Marker({ element: pin("destination") }).setLngLat([
        plan.destination.lon,
        plan.destination.lat,
      ]),
    ];
    markers.forEach((m) => m.addTo(map));

    const bounds = new maplibregl.LngLatBounds();
    for (const r of plan.routes) for (const p of r.polyline) bounds.extend(p);
    const narrow = window.matchMedia("(max-width: 767px)").matches;
    map.fitBounds(bounds, {
      padding: narrow ? 40 : { top: 60, bottom: 140, left: 60, right: 60 },
      duration: 700,
    });
    return () => markers.forEach((m) => m.remove());
  }, [ready, plan]);

  // Heatmap data: whenever a new heatmap arrives.
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    const src = map.getSource("heat") as GeoJSONSource;
    if (!heatmap || heatmap.points.length === 0) {
      src.setData(EMPTY);
      return;
    }
    src.setData(heatmapGeoJSON(heatmap));
    const lat = heatmap.points.reduce((s, p) => s + p[1], 0) / heatmap.points.length;
    map.setPaintProperty("heat", "heatmap-radius", heatRadius(gridSpacingMiles(heatmap.points), lat));
  }, [ready, heatmap]);

  // Store-driven updates (no React re-render).
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;

    const applyEmphasis = (sel: string | null, hov: string | null) => {
      const e = emphasis(sel, hov);
      map.setPaintProperty("route-seg", "line-width", e.lineWidth);
      map.setPaintProperty("route-seg", "line-opacity", e.lineOpacity);
      map.setPaintProperty("route-casing", "line-width", e.casingWidth);
      map.setPaintProperty("route-casing", "line-opacity", e.casingOpacity);
      map.setLayoutProperty("route-seg", "line-sort-key", e.sortKey);
      map.setLayoutProperty("route-casing", "line-sort-key", e.sortKey);
      map.setPaintProperty("checkpoints", "circle-radius", e.cpRadius);
      map.setPaintProperty("checkpoints", "circle-opacity", e.cpOpacity);
      map.setPaintProperty("checkpoints", "circle-stroke-opacity", e.cpOpacity);
      map.setLayoutProperty("checkpoints", "circle-sort-key", e.sortKey);
      map.setPaintProperty("route-labels", "text-opacity", e.labelOpacity);
    };

    let truck: maplibregl.Marker | null = null;
    const firstHour = heatmap?.hours[0] ?? Math.floor(Date.now() / 3_600_000) * 3600;
    const applyTruck = (hour: number, sel: string | null) => {
      const route = plan?.routes.find((r) => r.id === sel);
      if (!route) {
        truck?.remove();
        truck = null;
        return;
      }
      const state = truckAt(route, (firstHour + hour * 3600) * 1000);
      if (!truck) truck = new maplibregl.Marker({ element: truckEl() }).setLngLat(state.lonlat).addTo(map);
      truck.setLngLat(state.lonlat);
      const el = truck.getElement();
      el.dataset.status = state.status;
      el.title =
        state.status === "driving"
          ? `Route ${route.id}: mile ${Math.round(state.mile)} at this hour`
          : state.status === "before"
            ? "Not departed yet at this hour"
            : "Arrived by this hour";
    };

    const applyHeat = (hour: number, metric: HeatMetric, visible: boolean) => {
      map.setPaintProperty("heat", "heatmap-weight", heatWeight(metric, hour));
      map.setLayoutProperty("heat", "visibility", visible ? "visible" : "none");
    };

    let popup: maplibregl.Popup | null = null;
    const applyFocus = (focus: { routeId: string; index: number } | null) => {
      popup?.remove();
      popup = null;
      const route = plan?.routes.find((r) => r.id === focus?.routeId);
      const cp = focus && route?.checkpoints[focus.index];
      if (!route || !cp || !focus) return;
      popup = new maplibregl.Popup({ offset: 10, maxWidth: "280px", focusAfterOpen: false })
        .setLngLat([cp.lon, cp.lat])
        .setDOMContent(checkpointPopup(route.id, cp, focus.index === route.checkpoints.length - 1))
        .addTo(map);
      popup.on("close", () => {
        if (useUi.getState().focusedCheckpoint === focus) useUi.getState().clearFocus();
      });
      if (!map.getBounds().contains([cp.lon, cp.lat])) map.easeTo({ center: [cp.lon, cp.lat], duration: 400 });
    };

    const s = useUi.getState();
    applyEmphasis(s.selectedRouteId, s.hoveredRouteId);
    applyHeat(s.hour, s.metric, s.heatmapVisible);
    applyTruck(s.hour, s.selectedRouteId);
    applyFocus(s.focusedCheckpoint);

    const unsub = useUi.subscribe((now, prev) => {
      if (now.selectedRouteId !== prev.selectedRouteId || now.hoveredRouteId !== prev.hoveredRouteId)
        applyEmphasis(now.selectedRouteId, now.hoveredRouteId);
      if (now.hour !== prev.hour || now.metric !== prev.metric || now.heatmapVisible !== prev.heatmapVisible)
        applyHeat(now.hour, now.metric, now.heatmapVisible);
      if (now.hour !== prev.hour || now.selectedRouteId !== prev.selectedRouteId)
        applyTruck(now.hour, now.selectedRouteId);
      if (now.focusedCheckpoint !== prev.focusedCheckpoint) applyFocus(now.focusedCheckpoint);
    });
    return () => {
      unsub();
      popup?.remove();
      truck?.remove();
    };
  }, [ready, plan, heatmap]);

  return (
    <div className="relative h-full w-full">
      <div ref={container} className="h-full w-full" role="region" aria-label="Route map" />
      {failed && (
        <div className="absolute inset-0 grid place-items-center bg-slate-100 text-sm text-slate-600">
          The base map could not load. Routes and results are still listed in the sidebar.
        </div>
      )}
    </div>
  );
}
