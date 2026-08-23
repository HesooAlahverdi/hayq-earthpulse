import type {
  MonitoringSiteFeature,
  MonitoringSiteSourceRead,
  SatelliteSceneRead,
  SceneQualitySummary,
  SpectralComparisonArtifactRead,
  SpectralComparisonRunRead,
} from "../types";

// Shape of apps/web/public/demo/data/snapshot.json (Milestone 6A-Free) --
// a frozen, sanitized copy of the approved Artsvanik presentation data.
// Mirrors docs/deployment/free-cloudflare-pages.md and
// apps/web/scripts/snapshot.schema.json (the on-disk JSON Schema used by
// scripts/validate-demo-snapshot.mjs). Every field here is a subset of the
// live API's own response types (../types.ts) -- nothing is reshaped, so
// StaticSnapshotDataProvider can hand these straight to components.
export type DemoSnapshot = {
  schemaVersion: string;
  generatedAt: string;
  site: MonitoringSiteFeature;
  sources: MonitoringSiteSourceRead[];
  scenes: SatelliteSceneRead[];
  sceneQualitySummary: SceneQualitySummary;
  spectralComparisonRun: SpectralComparisonRunRead;
  // Each artifact's PNG lives at apps/web/public/demo/artifacts/${id}.png --
  // a deterministic name derived from `id`, so no filesystem path ever
  // needs to appear in this JSON (see spectralArtifactContentUrl below).
  spectralComparisonArtifacts: SpectralComparisonArtifactRead[];
};
