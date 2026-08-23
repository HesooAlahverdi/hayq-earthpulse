import type {
  SpectralComparisonArtifactRead,
  SpectralComparisonRunRead,
  SpectralIndexName,
} from "./types";

// Required wording (verbatim) -- Milestone 5C-2. Never replaced with a
// verdict-style label ("anomaly detected", "pollution detected", "safe"/
// "unsafe", "stable"/"unstable", "high risk"/"low risk").
export const OBSERVED_DIFFERENCE_WORDING =
  "Observed spectral differences within an exploratory 5 km search AOI.";
export const AOI_NOT_BOUNDARY_WORDING =
  "This AOI is not the facility boundary, impact zone, or risk zone.";
export const NO_CONCLUSION_WORDING =
  "These results do not establish pollution, leakage, structural instability, " +
  "environmental damage, or safety conditions.";

export const SPECTRAL_INDEX_NAMES: SpectralIndexName[] = [
  "NDVI",
  "NDWI",
  "MNDWI",
  "NDMI",
  "NBR",
];

export type SpectralViewOption = "rgb" | "false_color" | SpectralIndexName;

export const SPECTRAL_VIEW_OPTIONS: SpectralViewOption[] = [
  "rgb",
  "false_color",
  ...SPECTRAL_INDEX_NAMES,
];

export function formatViewLabel(view: SpectralViewOption): string {
  if (view === "rgb") return "RGB (true color)";
  if (view === "false_color") return "False color";
  return view;
}

function isIndexView(view: SpectralViewOption): view is SpectralIndexName {
  return view !== "rgb" && view !== "false_color";
}

// Maps the currently-selected view to the artifact_type basenames the
// backend actually registered (Milestone 5C-2's `_write_previews`).
export function beforeArtifactType(view: SpectralViewOption): string {
  if (view === "rgb") return "before_rgb";
  if (view === "false_color") return "before_false_color";
  return `index_${view.toLowerCase()}_before`;
}

export function afterArtifactType(view: SpectralViewOption): string {
  if (view === "rgb") return "after_rgb";
  if (view === "false_color") return "after_false_color";
  return `index_${view.toLowerCase()}_after`;
}

// Only indices have a difference preview -- RGB/false-color are visual
// context only, never differenced.
export function differenceArtifactType(view: SpectralViewOption): string | null {
  if (!isIndexView(view)) return null;
  return `index_${view.toLowerCase()}_difference`;
}

export function findArtifactByType(
  artifacts: SpectralComparisonArtifactRead[],
  artifactType: string | null
): SpectralComparisonArtifactRead | null {
  if (!artifactType) return null;
  return artifacts.find((a) => a.artifact_type === artifactType) ?? null;
}

export function formatAcquisitionDatePair(before: string, after: string): string {
  const format = (iso: string) => {
    const parsed = new Date(iso);
    return Number.isNaN(parsed.getTime())
      ? iso
      : parsed.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
  };
  return `${format(before)} → ${format(after)}`;
}

// The scenes' own acquisition dates -- distinct from the run's
// started_at/completed_at, which are processing timestamps, not the
// imagery dates.
export function formatRunAcquisitionDatePair(run: SpectralComparisonRunRead): string {
  return formatAcquisitionDatePair(
    run.result_summary.before_acquisition_datetime,
    run.result_summary.after_acquisition_datetime
  );
}

export function formatResolutionAndCrs(run: SpectralComparisonRunRead): string {
  const crs = run.processing_parameters.target_crs ?? "unknown CRS";
  return `${run.target_resolution_m} m resolution, ${crs}`;
}

export function formatAoiPixelCounts(run: SpectralComparisonRunRead): string {
  const stats = run.result_summary.valid_pixel_stats;
  return `${stats.circular_aoi_pixel_count.toLocaleString()} pixels within the circular AOI (of ${stats.square_grid_pixel_count.toLocaleString()} in the square analysis grid)`;
}

export function formatValidPixelCount(run: SpectralComparisonRunRead): string {
  const stats = run.result_summary.valid_pixel_stats;
  return `${stats.intersection_valid_count.toLocaleString()} valid pixels (before and after)`;
}

export function formatBytesRead(bytesRead: number): string {
  const mb = bytesRead / (1024 * 1024);
  return `${mb.toFixed(1)} MB read (windowed, not a full download)`;
}

export function formatAlgorithm(run: SpectralComparisonRunRead): string {
  return `${run.algorithm_name} v${run.algorithm_version}`;
}

export function formatMedianDifference(value: number | null): string {
  if (value === null) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(4)}`;
}

export function formatEffectSize(value: number | null): string {
  if (value === null) return "not meaningful (zero variance)";
  return value.toFixed(3);
}

export function formatMedian(value: number | null): string {
  return value === null ? "—" : value.toFixed(4);
}

// --- Presentation-layer wording and explanations (Milestone 5D) ----------
//
// Additive only -- no formula, statistic, or persisted value is computed or
// altered here. Plain-language explanations for a non-technical audience,
// shown alongside (never instead of) the exact figures above.

export const EXPLORATORY_ANALYSIS_DISCLAIMER =
  "Exploratory analysis — not an environmental or safety conclusion.";

// Required wording (verbatim) -- never replaced with a verdict-style claim.
export const INDEX_LIMITATION_WORDING =
  "Individual indices do not independently prove pollution, leakage, " +
  "environmental damage, structural instability, or risk.";

export const VIEW_EXPLANATIONS: Record<SpectralViewOption, string> = {
  rgb: "Natural-color satellite view.",
  false_color: "Highlights vegetation and surface differences.",
  NDVI: "Vegetation greenness response.",
  NDWI: "Water-related spectral response.",
  MNDWI: "Open-water enhancement.",
  NDMI: "Vegetation and soil-moisture response.",
  NBR: "Vegetation and surface-condition response.",
};

export function formatViewExplanation(view: SpectralViewOption): string {
  return VIEW_EXPLANATIONS[view];
}
