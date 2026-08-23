import { describe, expect, it } from "vitest";

import { filterFeaturesByType } from "./filters";
import type { MonitoringSiteFeature } from "./types";

function makeFeature(id: string, siteType: MonitoringSiteFeature["properties"]["site_type"]): MonitoringSiteFeature {
  return {
    type: "Feature",
    id,
    geometry: { type: "Point", coordinates: [0, 0] },
    properties: {
      name: `Site ${id}`,
      slug: `site-${id}`,
      site_type: siteType,
      operational_status: "active",
      marz: "Test Marz",
      municipality: null,
      boundary: null,
      source_name: null,
      source_url: null,
      data_quality: "synthetic",
      supporting_source_count: 0,
      last_verified_at: null,
      is_demo: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  };
}

describe("filterFeaturesByType", () => {
  const features = [
    makeFeature("1", "mine"),
    makeFeature("2", "lake"),
    makeFeature("3", "mine"),
    makeFeature("4", "landfill"),
  ];

  it("returns only features matching the selected types", () => {
    const result = filterFeaturesByType(features, new Set(["mine"]));
    expect(result.map((f) => f.id)).toEqual(["1", "3"]);
  });

  it("returns features matching any of several selected types", () => {
    const result = filterFeaturesByType(features, new Set(["lake", "landfill"]));
    expect(result.map((f) => f.id)).toEqual(["2", "4"]);
  });

  it("returns an empty array when no types are selected", () => {
    const result = filterFeaturesByType(features, new Set());
    expect(result).toEqual([]);
  });

  it("returns all features when every type is selected", () => {
    const result = filterFeaturesByType(
      features,
      new Set(["mine", "lake", "landfill", "tailings_facility", "river_segment", "forest_zone", "other"])
    );
    expect(result).toHaveLength(4);
  });

  it("returns an empty array when the source collection is empty", () => {
    expect(filterFeaturesByType([], new Set(["mine"]))).toEqual([]);
  });
});
