import type {
  HealthResponse,
  MonitoringSiteFeatureCollection,
  MonitoringSiteSourceList,
  ReadyResponse,
  SatelliteSceneList,
  SceneQualitySummary,
  SpectralComparisonArtifactList,
  SpectralComparisonRunList,
} from "../types";

// The one shape both the full-stack API client and the static-snapshot
// reader must implement (Milestone 6A-Free). @/lib/api picks one
// implementation at module load time based on lib/demoMode.ts; every
// component keeps calling the same @/lib/api functions regardless of which
// implementation is active.
export type DataProvider = {
  fetchHealth(): Promise<HealthResponse | null>;
  fetchReady(): Promise<ReadyResponse | null>;
  fetchSites(): Promise<MonitoringSiteFeatureCollection | null>;
  fetchSiteSources(siteId: string): Promise<MonitoringSiteSourceList | null>;
  fetchSiteScenes(siteId: string): Promise<SatelliteSceneList | null>;
  fetchSiteSceneQualitySummary(siteId: string): Promise<SceneQualitySummary | null>;
  fetchSiteSpectralComparisons(siteId: string): Promise<SpectralComparisonRunList | null>;
  fetchSpectralComparisonArtifacts(runId: string): Promise<SpectralComparisonArtifactList | null>;
  spectralArtifactContentUrl(artifactId: string): string;
};
