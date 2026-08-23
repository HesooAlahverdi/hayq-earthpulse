import { describe, expect, it } from "vitest";

import {
  findAssessmentForScene,
  formatAlgorithm,
  formatAoiObstruction,
  formatAssessedCount,
  formatAssessmentDate,
  formatClearObservationPercentage,
  formatSuitableCount,
  TECHNICAL_SCREENING_DISCLAIMER,
} from "./quality";
import type { SceneQualityAssessmentRead, SceneQualitySummary } from "./types";

function makeAssessment(overrides: Partial<SceneQualityAssessmentRead> = {}): SceneQualityAssessmentRead {
  return {
    id: "assessment-1",
    monitoring_site_id: "site-1",
    satellite_scene_id: "scene-1",
    assessment_type: "sentinel2_scl_aoi_cloud_obstruction",
    algorithm_name: "Sen2Cor Scene Classification (SCL)",
    algorithm_version: "05.12",
    aoi_label: "5km search AOI around site point (not a facility boundary)",
    source_provider: "planetary_computer",
    matched_provider_item_id: "pc-item-1",
    match_method: "acquisition_datetime+mgrs_tile+platform+spatial_intersection",
    match_confidence: "unambiguous",
    scl_asset_url: "https://example.test/scl.tif",
    total_pixels: 1000,
    valid_pixels: 950,
    class_counts: {},
    no_data_fraction: 0.05,
    cloud_shadow_fraction: 0.0,
    medium_cloud_fraction: 0.02,
    high_cloud_fraction: 0.0,
    cirrus_fraction: 0.0,
    snow_ice_fraction: 0.0,
    combined_obstructed_fraction: 0.02,
    clear_observation_fraction: 0.98,
    bytes_read: 12345,
    status: "completed",
    error_message: null,
    assessed_at: "2026-08-22T00:00:00Z",
    ...overrides,
  };
}

function makeSummary(overrides: Partial<SceneQualitySummary> = {}): SceneQualitySummary {
  return {
    monitoring_site_id: "site-1",
    aoi_label: "5km search AOI around site point (not a facility boundary)",
    total_catalogued_scenes: 14,
    assessed_scene_count: 1,
    technically_suitable_count: 1,
    unassessed_scene_count: 13,
    failed_count: 0,
    latest_assessed_acquisition: "2026-08-08T07:46:09Z",
    best_scene_id: "scene-1",
    best_clear_observation_fraction: 0.98,
    assessments: [],
    ...overrides,
  };
}

describe("formatAoiObstruction", () => {
  it("formats a fraction as a percentage, labeled as AOI obstruction", () => {
    expect(formatAoiObstruction(0.02)).toBe("AOI cloud obstruction: 2.0%");
  });

  it("is textually distinct from provider scene cloud cover", () => {
    const text = formatAoiObstruction(0.5);
    expect(text).not.toMatch(/provider/i);
    expect(text).toMatch(/AOI/);
  });
});

describe("findAssessmentForScene", () => {
  it("returns null when there is no summary", () => {
    expect(findAssessmentForScene(null, "scene-1")).toBeNull();
  });

  it("returns null when no assessment matches the scene id", () => {
    const summary = makeSummary({
      assessments: [makeAssessment({ satellite_scene_id: "other-scene" })],
    });
    expect(findAssessmentForScene(summary, "scene-1")).toBeNull();
  });

  it("ignores a failed assessment for the matching scene", () => {
    const summary = makeSummary({
      technically_suitable_count: 0,
      best_scene_id: null,
      best_clear_observation_fraction: null,
      assessments: [makeAssessment({ status: "failed" })],
    });
    expect(findAssessmentForScene(summary, "scene-1")).toBeNull();
  });

  it("returns the completed assessment for the matching scene", () => {
    const assessment = makeAssessment();
    const summary = makeSummary({ assessments: [assessment] });
    expect(findAssessmentForScene(summary, "scene-1")).toEqual(assessment);
  });
});

describe("formatAssessedCount", () => {
  it("reports N of M scenes quality-assessed", () => {
    expect(formatAssessedCount(3, 14)).toBe("3 of 14 scenes quality-assessed");
  });
});

describe("formatSuitableCount", () => {
  it("uses singular phrasing for exactly one", () => {
    expect(formatSuitableCount(1)).toBe("1 technically suitable for optical analysis");
  });

  it("uses plural phrasing for zero or many, and never claims safety", () => {
    expect(formatSuitableCount(3)).toBe("3 technically suitable for optical analysis");
    expect(formatSuitableCount(3)).not.toMatch(/safe/i);
    expect(formatSuitableCount(3)).not.toMatch(/risk/i);
  });
});

describe("formatClearObservationPercentage", () => {
  it("formats a fraction as a percentage", () => {
    expect(formatClearObservationPercentage(1.0)).toBe("AOI clear-observation: 100.0%");
  });
});

describe("formatAssessmentDate", () => {
  it("formats a valid ISO datetime", () => {
    expect(formatAssessmentDate("2026-08-08T07:46:09Z")).toMatch(/2026/);
    expect(formatAssessmentDate("2026-08-08T07:46:09Z")).toMatch(/Assessed/);
  });

  it("handles an unparsable date gracefully", () => {
    expect(formatAssessmentDate("not-a-date")).toBe("Assessed on an unknown date");
  });
});

describe("formatAlgorithm", () => {
  it("combines algorithm name and version", () => {
    expect(formatAlgorithm("Sen2Cor Scene Classification (SCL)", "05.12")).toBe(
      "Sen2Cor Scene Classification (SCL) v05.12"
    );
  });
});

describe("TECHNICAL_SCREENING_DISCLAIMER", () => {
  it("never implies an environmental, safety, or risk conclusion", () => {
    const text = TECHNICAL_SCREENING_DISCLAIMER.toLowerCase();
    expect(text).toMatch(/technical screening/);
    expect(text).not.toMatch(/safe|unsafe|risk|stable|anomaly|pollution/);
  });
});
