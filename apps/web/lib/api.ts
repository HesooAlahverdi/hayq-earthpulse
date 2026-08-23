import { isStaticDemoMode } from "./demoMode";
import { apiDataProvider, getApiUrl } from "./providers/apiDataProvider";
import { staticSnapshotDataProvider } from "./providers/staticSnapshotDataProvider";
import type { DataProvider } from "./providers/types";

// The one place that chooses between the full local/full-stack mode
// (FastAPI + PostgreSQL/PostGIS) and static demo mode (Milestone 6A-Free,
// NEXT_PUBLIC_DEMO_MODE=static, no backend). Every component below imports
// only the plain functions re-exported here -- none of them branch on
// demo mode themselves. See lib/demoMode.ts and
// lib/providers/{apiDataProvider,staticSnapshotDataProvider}.ts.
const provider: DataProvider = isStaticDemoMode() ? staticSnapshotDataProvider : apiDataProvider;

export { getApiUrl };

export const fetchHealth = provider.fetchHealth;
export const fetchReady = provider.fetchReady;
export const fetchSites = provider.fetchSites;
export const fetchSiteSources = provider.fetchSiteSources;
export const fetchSiteScenes = provider.fetchSiteScenes;
export const fetchSiteSceneQualitySummary = provider.fetchSiteSceneQualitySummary;
export const fetchSiteSpectralComparisons = provider.fetchSiteSpectralComparisons;
export const fetchSpectralComparisonArtifacts = provider.fetchSpectralComparisonArtifacts;
export const spectralArtifactContentUrl = provider.spectralArtifactContentUrl;
