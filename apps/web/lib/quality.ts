import type { SceneQualityAssessmentRead, SceneQualitySummary } from "./types";

// Deliberately a distinct label from "Provider scene cloud cover"
// (lib/satellite.ts#formatCloudCover): this is the AOI-specific SCL
// cloud/shadow/snow obstruction fraction from Milestone 5B-1's quality
// assessment, not the provider's whole-scene/tile cloud cover figure.
// Never phrased as a risk or anomaly finding -- see
// docs/scene-quality-assessment.md.
export function formatAoiObstruction(combinedObstructedFraction: number): string {
  return `AOI cloud obstruction: ${(combinedObstructedFraction * 100).toFixed(1)}%`;
}

export function findAssessmentForScene(
  summary: SceneQualitySummary | null,
  sceneId: string
): SceneQualityAssessmentRead | null {
  if (!summary) return null;
  const match = summary.assessments.find(
    (a) => a.satellite_scene_id === sceneId && a.status === "completed"
  );
  return match ?? null;
}

// "N of M scenes quality-assessed" -- site-level coverage, independent of
// which single scene is currently displayed.
export function formatAssessedCount(assessedCount: number, totalCatalogued: number): string {
  return `${assessedCount} of ${totalCatalogued} scenes quality-assessed`;
}

export function formatSuitableCount(suitableCount: number): string {
  return suitableCount === 1
    ? "1 technically suitable for optical analysis"
    : `${suitableCount} technically suitable for optical analysis`;
}

// AOI clear-observation, distinct from both "Provider scene cloud cover"
// and "AOI cloud obstruction" (its complement) -- shown as its own figure
// since it's what candidates are ranked by.
export function formatClearObservationPercentage(clearObservationFraction: number): string {
  return `AOI clear-observation: ${(clearObservationFraction * 100).toFixed(1)}%`;
}

export function formatAssessmentDate(isoDatetime: string): string {
  const parsed = new Date(isoDatetime);
  if (Number.isNaN(parsed.getTime())) return "Assessed on an unknown date";
  return `Assessed ${parsed.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" })}`;
}

export function formatAlgorithm(algorithmName: string, algorithmVersion: string): string {
  return `${algorithmName} v${algorithmVersion}`;
}

// This is the only characterization of "suitable" ever shown: a technical
// screening pass, never an environmental, safety, or risk conclusion. See
// docs/scene-quality-assessment.md.
export const TECHNICAL_SCREENING_DISCLAIMER =
  "Technical screening only — not an environmental conclusion";
