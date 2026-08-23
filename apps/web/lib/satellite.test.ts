import { describe, expect, it } from "vitest";

import {
  findLatestScene,
  formatAcquisitionDate,
  formatAnalysisSuitability,
  formatCloudCover,
  formatCollectionAndPlatform,
  formatProviderAttribution,
  formatSceneCount,
} from "./satellite";
import type { SatelliteSceneRead } from "./types";

function makeScene(overrides: Partial<SatelliteSceneRead> = {}): SatelliteSceneRead {
  return {
    id: "scene-1",
    provider: "copernicus",
    collection: "sentinel-2-l2a",
    external_item_id: "S2A_MSIL2A_...",
    platform: "sentinel-2a",
    constellation: "sentinel-2",
    acquisition_datetime: "2026-08-10T07:36:21Z",
    bbox: [46.35, 39.1, 46.57, 39.32],
    cloud_cover: 12.4,
    orbit_direction: "descending",
    relative_orbit: 92,
    processing_level: "L2A",
    asset_names: ["B04", "B08"],
    source_url: "https://example.test/items/1",
    discovered_at: "2026-08-22T00:00:00Z",
    checksum: "a".repeat(64),
    suitable_for_analysis: null,
    ...overrides,
  };
}

describe("formatSceneCount", () => {
  it("uses singular phrasing for exactly one scene", () => {
    expect(formatSceneCount(1)).toBe("1 catalogued scene");
  });

  it("uses plural phrasing for zero or many scenes", () => {
    expect(formatSceneCount(0)).toBe("0 catalogued scenes");
    expect(formatSceneCount(5)).toBe("5 catalogued scenes");
  });
});

describe("findLatestScene", () => {
  it("returns null for an empty list", () => {
    expect(findLatestScene([])).toBeNull();
  });

  it("returns the scene with the most recent acquisition_datetime", () => {
    const older = makeScene({ id: "older", acquisition_datetime: "2026-08-01T00:00:00Z" });
    const newer = makeScene({ id: "newer", acquisition_datetime: "2026-08-15T00:00:00Z" });

    expect(findLatestScene([older, newer])?.id).toBe("newer");
    expect(findLatestScene([newer, older])?.id).toBe("newer");
  });
});

describe("formatAcquisitionDate", () => {
  it("formats a valid ISO datetime", () => {
    expect(formatAcquisitionDate("2026-08-10T07:36:21Z")).toMatch(/2026/);
  });

  it("reports an unknown date for an unparsable string", () => {
    expect(formatAcquisitionDate("not-a-date")).toBe("Unknown date");
  });
});

describe("formatCollectionAndPlatform", () => {
  it("combines collection and platform when both are present", () => {
    expect(
      formatCollectionAndPlatform({ collection: "sentinel-2-l2a", platform: "sentinel-2a" })
    ).toBe("sentinel-2-l2a · sentinel-2a");
  });

  it("falls back to the collection alone when platform is missing", () => {
    expect(formatCollectionAndPlatform({ collection: "sentinel-2-l2a", platform: null })).toBe(
      "sentinel-2-l2a"
    );
  });
});

describe("formatCloudCover", () => {
  it("reports not-reported when cloud cover is null", () => {
    expect(formatCloudCover(null)).toBe("Provider scene cloud cover: not reported");
  });

  it("formats a numeric cloud cover percentage, labeled as provider scene-level", () => {
    expect(formatCloudCover(12.4)).toBe("Provider scene cloud cover: 12.4%");
  });

  it("never frames the figure as AOI-level cloud cover", () => {
    expect(formatCloudCover(12.4)).not.toMatch(/AOI/i);
    expect(formatCloudCover(12.4)).not.toMatch(/Artsvanik/i);
  });
});

describe("formatAnalysisSuitability", () => {
  it("reports not-assessed when suitability is null", () => {
    expect(formatAnalysisSuitability(null)).toBe("Analysis suitability not assessed");
  });

  it("reports suitable/not-suitable for a determined value", () => {
    expect(formatAnalysisSuitability(true)).toBe("Suitable for analysis");
    expect(formatAnalysisSuitability(false)).toBe("Not suitable for analysis");
  });
});

describe("formatProviderAttribution", () => {
  it("maps known provider ids to a readable name", () => {
    expect(formatProviderAttribution("copernicus")).toBe(
      "Source: Copernicus Data Space Ecosystem"
    );
    expect(formatProviderAttribution("planetary_computer")).toBe(
      "Source: Microsoft Planetary Computer"
    );
  });

  it("falls back to the raw provider id for an unknown provider", () => {
    expect(formatProviderAttribution("some_future_provider")).toBe("Source: some_future_provider");
  });
});
