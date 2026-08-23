import type { LngLatBoundsLike } from "maplibre-gl";
import type { StyleSpecification } from "maplibre-gl";

// Armenia's public national bounding box (approximate, from public
// geographic reference data -- not a monitoring-site geometry), used to fit
// the initial map view to the whole country. [west, south, east, north].
export const ARMENIA_BOUNDS: LngLatBoundsLike = [43.45, 38.74, 46.62, 41.3];

// Padding (px) around the fitted bounds so the country isn't flush against
// the viewport edges.
export const ARMENIA_BOUNDS_PADDING = 32;

// Yerevan's public location -- Armenia's capital sits centrally enough in
// the country that fitting ARMENIA_BOUNDS above always keeps it in view;
// kept here only as a documented, testable checkpoint for that guarantee.
export const YEREVAN_COORDINATES: [number, number] = [44.5152, 40.1792];

// How long to wait for a basemap attempt (primary or fallback) to reach
// 'idle' before treating it as failed and moving on.
export const MAP_LOAD_TIMEOUT_MS = 8000;

// A raster PNG source needs no sprite, no glyphs, and only one hostname --
// far fewer moving parts than a remote vector style, and the reason this
// project switched away from CARTO's vector style: in some real browsers
// the vector tile requests (served from tiles-a/b/c/d.basemaps.cartocdn.com)
// never completed, leaving only the vector style's near-black background
// layer visible. Passing a literal style object also means MapLibre never
// has to fetch a style.json before it can start rendering.
//
// Usage limits: CARTO's basemaps are free for prototype/evaluation use
// without an API key, subject to fair use (no heavy/production traffic) --
// see https://carto.com/basemaps. Attribution is included in the source
// below and rendered by MapLibre's default AttributionControl; do not
// remove it.
export const PRIMARY_BASEMAP_STYLE: StyleSpecification = {
  version: 8,
  name: "CARTO Dark Matter (raster)",
  sources: {
    "carto-dark": {
      type: "raster",
      tiles: ["https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"],
      tileSize: 256,
      minzoom: 0,
      maxzoom: 20,
      attribution:
        '© <a href="https://carto.com/attributions" target="_blank" rel="noopener noreferrer">CARTO</a>, ' +
        '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors',
    },
  },
  layers: [
    {
      id: "carto-dark-layer",
      type: "raster",
      source: "carto-dark",
    },
  ],
};

// Fallback used only if the primary provider fails to load or times out.
// OpenStreetMap's standard tile server is free without an API key but its
// usage policy (https://operations.osmfoundation.org/policies/tiles/)
// expects light, occasional traffic and a descriptive User-Agent -- fine
// for this rare, per-user fallback path, but this should not become the
// primary/default source of sustained tile traffic.
export const FALLBACK_BASEMAP_STYLE: StyleSpecification = {
  version: 8,
  name: "OpenStreetMap (raster, fallback)",
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      minzoom: 0,
      maxzoom: 19,
      attribution:
        '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors',
    },
  },
  layers: [
    {
      id: "osm-layer",
      type: "raster",
      source: "osm",
    },
  ],
};

// --- Selected-site focus and drawer-aware camera padding (Milestone 5D) --

// Zoom level used when focusing the map on a selected site -- close enough
// for a useful local/regional view. Deliberately a fixed, modest zoom
// (never a fitBounds to some derived/default extent), so selecting a site
// can never zoom the camera *out* toward, e.g., Iraq or the wider Middle
// East.
export const SITE_FOCUS_ZOOM = 12;

// Kept in sync with `.site-details-drawer`'s desktop width in globals.css
// (which itself varies ~480-560px via `clamp()`). Used only to keep a
// newly-selected site's marker visible in the portion of the map not
// covered by the drawer -- an approximation for camera framing, not a
// pixel-exact layout measurement.
export const DETAILS_DRAWER_WIDTH_PX = 520;

export type MapPadding = { top: number; bottom: number; left: number; right: number };

// Shifts the map's effective visual center left, out from under the
// drawer, whenever the drawer is open -- so a newly-selected marker never
// ends up hidden behind it.
export function computeDrawerAwareMapPadding(drawerOpen: boolean): MapPadding {
  return { top: 0, bottom: 0, left: 0, right: drawerOpen ? DETAILS_DRAWER_WIDTH_PX : 0 };
}

export function buildSiteFocusCameraOptions(
  lng: number,
  lat: number,
  drawerOpen: boolean
): { center: [number, number]; zoom: number; padding: MapPadding } {
  return {
    center: [lng, lat],
    zoom: SITE_FOCUS_ZOOM,
    padding: computeDrawerAwareMapPadding(drawerOpen),
  };
}

// "Return to Armenia view" re-fits the same national bounds as the initial
// mount, with the drawer's width folded into the padding so the fitted
// view isn't skewed off-center behind an open drawer.
export function buildArmeniaReturnPadding(drawerOpen: boolean): MapPadding {
  return {
    top: ARMENIA_BOUNDS_PADDING,
    bottom: ARMENIA_BOUNDS_PADDING,
    left: ARMENIA_BOUNDS_PADDING,
    right: ARMENIA_BOUNDS_PADDING + (drawerOpen ? DETAILS_DRAWER_WIDTH_PX : 0),
  };
}

export const RETURN_TO_ARMENIA_LABEL = "Return to Armenia view";
