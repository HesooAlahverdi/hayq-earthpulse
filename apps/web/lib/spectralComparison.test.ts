import { describe, expect, it } from "vitest";

import {
  AOI_NOT_BOUNDARY_WORDING,
  EXPLORATORY_ANALYSIS_DISCLAIMER,
  INDEX_LIMITATION_WORDING,
  afterArtifactType,
  beforeArtifactType,
  differenceArtifactType,
  findArtifactByType,
  formatAcquisitionDatePair,
  formatAlgorithm,
  formatAoiPixelCounts,
  formatBytesRead,
  formatEffectSize,
  formatMedian,
  formatMedianDifference,
  formatResolutionAndCrs,
  formatRunAcquisitionDatePair,
  formatValidPixelCount,
  formatViewExplanation,
  NO_CONCLUSION_WORDING,
  OBSERVED_DIFFERENCE_WORDING,
  SPECTRAL_INDEX_NAMES,
  SPECTRAL_VIEW_OPTIONS,
} from "./spectralComparison";
import type {
  SpectralComparisonArtifactRead,
  SpectralComparisonRunRead,
} from "./types";

function makeRun(overrides: Partial<SpectralComparisonRunRead> = {}): SpectralComparisonRunRead {
  return {
    id: "run-1",
    monitoring_site_id: "site-1",
    before_scene_id: "scene-before",
    after_scene_id: "scene-after",
    control_scene_id: null,
    algorithm_name: "Sentinel-2 L2A NDVI/NDWI/MNDWI/NDMI/NBR exploratory spectral comparison",
    algorithm_version: "5C-1.0",
    aoi_label: "5.0km search AOI around site point (not a facility boundary)",
    target_resolution_m: 20,
    mask_definition: {},
    band_definitions: {},
    processing_parameters: { target_crs: "EPSG:32638" },
    status: "completed",
    result_summary: {
      indices: {},
      valid_pixel_stats: {
        square_grid_pixel_count: 251001,
        circular_aoi_pixel_count: 196261,
        before_valid_count: 196261,
        after_valid_count: 196261,
        intersection_valid_count: 196261,
      },
      aoi_disclaimer: AOI_NOT_BOUNDARY_WORDING,
      no_environmental_conclusion_disclaimer: NO_CONCLUSION_WORDING,
      scientific_limitations: ["SCL is not ground truth."],
      before_acquisition_datetime: "2026-07-26T07:58:11Z",
      after_acquisition_datetime: "2026-08-08T07:46:09Z",
    },
    bytes_read: 32877366,
    started_at: "2026-08-23T12:00:00Z",
    completed_at: "2026-08-23T12:05:00Z",
    error_message: null,
    ...overrides,
  };
}

function makeArtifact(
  overrides: Partial<SpectralComparisonArtifactRead> = {}
): SpectralComparisonArtifactRead {
  return {
    id: "artifact-1",
    comparison_run_id: "run-1",
    artifact_type: "before_rgb",
    media_type: "image/png",
    sha256: "a".repeat(64),
    width: 501,
    height: 655,
    file_size_bytes: 560020,
    created_at: "2026-08-23T12:05:00Z",
    ...overrides,
  };
}

describe("spectral comparison view -> artifact type mapping", () => {
  it("maps rgb to before_rgb / after_rgb with no difference", () => {
    expect(beforeArtifactType("rgb")).toBe("before_rgb");
    expect(afterArtifactType("rgb")).toBe("after_rgb");
    expect(differenceArtifactType("rgb")).toBeNull();
  });

  it("maps false_color to before_false_color / after_false_color with no difference", () => {
    expect(beforeArtifactType("false_color")).toBe("before_false_color");
    expect(afterArtifactType("false_color")).toBe("after_false_color");
    expect(differenceArtifactType("false_color")).toBeNull();
  });

  it("maps each index to its lowercased before/after/difference artifact types", () => {
    for (const index of SPECTRAL_INDEX_NAMES) {
      expect(beforeArtifactType(index)).toBe(`index_${index.toLowerCase()}_before`);
      expect(afterArtifactType(index)).toBe(`index_${index.toLowerCase()}_after`);
      expect(differenceArtifactType(index)).toBe(`index_${index.toLowerCase()}_difference`);
    }
  });

  it("exposes exactly 7 view options: rgb, false_color, and 5 indices", () => {
    expect(SPECTRAL_VIEW_OPTIONS).toHaveLength(7);
    expect(SPECTRAL_VIEW_OPTIONS).toContain("rgb");
    expect(SPECTRAL_VIEW_OPTIONS).toContain("false_color");
    for (const index of SPECTRAL_INDEX_NAMES) {
      expect(SPECTRAL_VIEW_OPTIONS).toContain(index);
    }
  });
});

describe("findArtifactByType", () => {
  it("finds the matching artifact by artifact_type", () => {
    const artifacts = [makeArtifact({ artifact_type: "before_rgb" }), makeArtifact({ artifact_type: "after_rgb", id: "artifact-2" })];
    const found = findArtifactByType(artifacts, "after_rgb");
    expect(found?.id).toBe("artifact-2");
  });

  it("returns null when the type is null (e.g. no difference for rgb)", () => {
    const artifacts = [makeArtifact()];
    expect(findArtifactByType(artifacts, null)).toBeNull();
  });

  it("returns null when nothing matches", () => {
    const artifacts = [makeArtifact({ artifact_type: "before_rgb" })];
    expect(findArtifactByType(artifacts, "index_ndvi_before")).toBeNull();
  });
});

describe("formatting helpers", () => {
  it("formats resolution and CRS together", () => {
    expect(formatResolutionAndCrs(makeRun())).toBe("20 m resolution, EPSG:32638");
  });

  it("formats AOI pixel counts distinguishing circular AOI from the square grid", () => {
    const text = formatAoiPixelCounts(makeRun());
    expect(text).toContain("196,261");
    expect(text).toContain("251,001");
    expect(text).toContain("circular AOI");
  });

  it("formats the jointly-valid pixel count", () => {
    expect(formatValidPixelCount(makeRun())).toBe("196,261 valid pixels (before and after)");
  });

  it("formats bytes read as MB and notes it is windowed", () => {
    const text = formatBytesRead(32877366);
    expect(text).toContain("31.4 MB");
    expect(text.toLowerCase()).toContain("not a full download");
  });

  it("formats algorithm name and version", () => {
    expect(formatAlgorithm(makeRun())).toContain("v5C-1.0");
  });

  it("formats acquisition date pairs", () => {
    const text = formatAcquisitionDatePair("2026-07-26T07:58:11Z", "2026-08-08T07:46:09Z");
    expect(text).toContain("2026");
    expect(text).toContain("→");
  });

  it("formats a run's before/after scene acquisition dates, not its processing timestamps", () => {
    const run = makeRun({
      started_at: "2026-08-23T10:00:00Z", // processing time -- must NOT appear
      completed_at: "2026-08-23T10:05:00Z",
    });
    const text = formatRunAcquisitionDatePair(run);
    expect(text).toContain("Jul 26, 2026");
    expect(text).toContain("Aug 8, 2026");
    expect(text).not.toContain("Aug 23");
  });

  it("formats median difference with an explicit sign", () => {
    expect(formatMedianDifference(-0.0715148506804778)).toBe("-0.0715");
    expect(formatMedianDifference(0.033762)).toBe("+0.0338");
    expect(formatMedianDifference(null)).toBe("—");
  });

  it("formats effect size, calling out zero-variance explicitly", () => {
    expect(formatEffectSize(-0.254)).toBe("-0.254");
    expect(formatEffectSize(null)).toBe("not meaningful (zero variance)");
  });

  it("formats a plain median value", () => {
    expect(formatMedian(0.5709147252504011)).toBe("0.5709");
    expect(formatMedian(null)).toBe("—");
  });
});

describe("required wording (Milestone 5C-2, item 12)", () => {
  it("matches the exact approved sentences, verbatim", () => {
    expect(OBSERVED_DIFFERENCE_WORDING).toBe(
      "Observed spectral differences within an exploratory 5 km search AOI."
    );
    expect(AOI_NOT_BOUNDARY_WORDING).toBe(
      "This AOI is not the facility boundary, impact zone, or risk zone."
    );
    expect(NO_CONCLUSION_WORDING).toBe(
      "These results do not establish pollution, leakage, structural instability, " +
        "environmental damage, or safety conditions."
    );
  });
});

describe("required wording (Milestone 5D)", () => {
  it("matches the exact concise exploratory-analysis disclaimer, verbatim", () => {
    expect(EXPLORATORY_ANALYSIS_DISCLAIMER).toBe(
      "Exploratory analysis — not an environmental or safety conclusion."
    );
  });

  it("matches the exact index-limitation wording, verbatim", () => {
    expect(INDEX_LIMITATION_WORDING).toBe(
      "Individual indices do not independently prove pollution, leakage, " +
        "environmental damage, structural instability, or risk."
    );
  });
});

describe("formatViewExplanation", () => {
  it("provides a plain-language explanation for every view option", () => {
    for (const option of SPECTRAL_VIEW_OPTIONS) {
      const explanation = formatViewExplanation(option);
      expect(explanation).toBeTruthy();
      expect(explanation.length).toBeGreaterThan(5);
    }
  });

  it("never uses verdict-style language in an index explanation", () => {
    for (const option of SPECTRAL_VIEW_OPTIONS) {
      const explanation = formatViewExplanation(option).toLowerCase();
      expect(explanation).not.toMatch(/pollution|leak|anomaly|unsafe|risk/);
    }
  });
});
