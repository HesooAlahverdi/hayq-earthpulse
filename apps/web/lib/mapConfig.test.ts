import { describe, expect, it } from "vitest";

import {
  ARMENIA_BOUNDS,
  ARMENIA_BOUNDS_PADDING,
  DETAILS_DRAWER_WIDTH_PX,
  FALLBACK_BASEMAP_STYLE,
  PRIMARY_BASEMAP_STYLE,
  RETURN_TO_ARMENIA_LABEL,
  SITE_FOCUS_ZOOM,
  YEREVAN_COORDINATES,
  buildArmeniaReturnPadding,
  buildSiteFocusCameraOptions,
  computeDrawerAwareMapPadding,
} from "./mapConfig";

function firstRasterSource(style: typeof PRIMARY_BASEMAP_STYLE) {
  const [source] = Object.values(style.sources);
  if (!source || source.type !== "raster") {
    throw new Error("expected a single raster source");
  }
  return source;
}

describe("mapConfig", () => {
  it("defines a national bounding box that fits the whole territory of Armenia", () => {
    const [west, south, east, north] = ARMENIA_BOUNDS as [number, number, number, number];
    expect(west).toBeLessThan(east);
    expect(south).toBeLessThan(north);
    // Sanity-check against Armenia's well-known extent (roughly 43-47E, 38-42N).
    expect(west).toBeGreaterThan(42);
    expect(east).toBeLessThan(48);
    expect(south).toBeGreaterThan(37);
    expect(north).toBeLessThan(43);
  });

  it("keeps Yerevan inside the fitted bounds", () => {
    const [west, south, east, north] = ARMENIA_BOUNDS as [number, number, number, number];
    const [lng, lat] = YEREVAN_COORDINATES;
    expect(lng).toBeGreaterThanOrEqual(west);
    expect(lng).toBeLessThanOrEqual(east);
    expect(lat).toBeGreaterThanOrEqual(south);
    expect(lat).toBeLessThanOrEqual(north);
  });

  it("uses a reasonable, non-zero padding so the country isn't flush against the viewport", () => {
    expect(ARMENIA_BOUNDS_PADDING).toBeGreaterThan(0);
    expect(ARMENIA_BOUNDS_PADDING).toBeLessThan(200);
  });

  it.each([
    ["primary", PRIMARY_BASEMAP_STYLE],
    ["fallback", FALLBACK_BASEMAP_STYLE],
  ])("%s style is a self-contained raster style with attribution", (_name, style) => {
    expect(style.version).toBe(8);
    expect(style.layers).toHaveLength(1);
    expect(style.layers[0].type).toBe("raster");

    const source = firstRasterSource(style);
    expect(source.tiles).toHaveLength(1);
    expect(source.tiles?.[0]).toMatch(/^https:\/\//);
    expect(source.attribution).toBeTruthy();
  });

  it("uses two different tile providers for primary vs. fallback", () => {
    const primaryUrl = firstRasterSource(PRIMARY_BASEMAP_STYLE).tiles?.[0] ?? "";
    const fallbackUrl = firstRasterSource(FALLBACK_BASEMAP_STYLE).tiles?.[0] ?? "";
    expect(new URL(primaryUrl).hostname).not.toBe(new URL(fallbackUrl).hostname);
  });
});

// --- Selected-site focus and drawer-aware camera padding (Milestone 5D) ---
//
// MapView itself (maplibre-gl, canvas/WebGL) isn't unit-tested in this
// project -- these pure functions are what MapView calls to build its
// camera options, so they're the practical, DOM-free place to verify the
// "zoom to a local view, never zoom out toward the wider region" and
// "keep the marker visible beside the drawer" requirements.

describe("SITE_FOCUS_ZOOM", () => {
  it("is a fixed, close-in zoom level -- never a country- or region-wide view", () => {
    // A country-fitting view for Armenia sits well below zoom 8; a truly
    // regional/Middle-East-wide view sits lower still. Anything at or
    // above 10 is a local/regional view, never that wide.
    expect(SITE_FOCUS_ZOOM).toBeGreaterThanOrEqual(10);
    expect(SITE_FOCUS_ZOOM).toBeLessThan(16);
  });
});

describe("computeDrawerAwareMapPadding", () => {
  it("adds no padding when the drawer is closed", () => {
    expect(computeDrawerAwareMapPadding(false)).toEqual({ top: 0, bottom: 0, left: 0, right: 0 });
  });

  it("pads the right edge by the drawer's width when the drawer is open", () => {
    const padding = computeDrawerAwareMapPadding(true);
    expect(padding.right).toBe(DETAILS_DRAWER_WIDTH_PX);
    expect(padding.top).toBe(0);
    expect(padding.left).toBe(0);
    expect(padding.bottom).toBe(0);
  });
});

describe("buildSiteFocusCameraOptions", () => {
  it("centers on the given coordinates at the fixed local-focus zoom", () => {
    const options = buildSiteFocusCameraOptions(46.460532, 39.212288, true);
    expect(options.center).toEqual([46.460532, 39.212288]);
    expect(options.zoom).toBe(SITE_FOCUS_ZOOM);
    expect(options.padding.right).toBe(DETAILS_DRAWER_WIDTH_PX);
  });

  it("never derives a wider/lower zoom just because the drawer is closed", () => {
    const options = buildSiteFocusCameraOptions(46.460532, 39.212288, false);
    expect(options.zoom).toBe(SITE_FOCUS_ZOOM);
  });
});

describe("buildArmeniaReturnPadding", () => {
  it("uses the same national padding on every edge when the drawer is closed", () => {
    expect(buildArmeniaReturnPadding(false)).toEqual({
      top: ARMENIA_BOUNDS_PADDING,
      bottom: ARMENIA_BOUNDS_PADDING,
      left: ARMENIA_BOUNDS_PADDING,
      right: ARMENIA_BOUNDS_PADDING,
    });
  });

  it("adds the drawer's width to only the right edge when the drawer is open", () => {
    const padding = buildArmeniaReturnPadding(true);
    expect(padding.right).toBe(ARMENIA_BOUNDS_PADDING + DETAILS_DRAWER_WIDTH_PX);
    expect(padding.left).toBe(ARMENIA_BOUNDS_PADDING);
  });
});

describe("RETURN_TO_ARMENIA_LABEL", () => {
  it("is a short, descriptive, non-empty control label", () => {
    expect(RETURN_TO_ARMENIA_LABEL.length).toBeGreaterThan(0);
    expect(RETURN_TO_ARMENIA_LABEL.toLowerCase()).toContain("armenia");
  });
});
