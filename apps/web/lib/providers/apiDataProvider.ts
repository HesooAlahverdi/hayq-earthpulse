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
import type { DataProvider } from "./types";

const DEFAULT_API_URL = "http://localhost:8000";

// Fetches run in the browser (the map and filters are interactive client
// state), so this must be a NEXT_PUBLIC_ variable baked in at build time --
// a server-only env var would not be reachable from the client bundle.
export function getApiUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL ?? DEFAULT_API_URL;
}

// Full local/full-stack mode (Docker Compose: Next.js + FastAPI +
// PostgreSQL/PostGIS). Every method below talks to the live HAYQ API. See
// lib/providers/staticSnapshotDataProvider.ts for the static-demo
// counterpart used when NEXT_PUBLIC_DEMO_MODE=static.
export const apiDataProvider: DataProvider = {
  async fetchHealth(): Promise<HealthResponse | null> {
    try {
      const res = await fetch(`${getApiUrl()}/health`, { cache: "no-store" });
      if (!res.ok) return null;
      return (await res.json()) as HealthResponse;
    } catch {
      return null;
    }
  },

  async fetchReady(): Promise<ReadyResponse | null> {
    try {
      const res = await fetch(`${getApiUrl()}/ready`, { cache: "no-store" });
      if (!res.ok) return null;
      return (await res.json()) as ReadyResponse;
    } catch {
      return null;
    }
  },

  async fetchSites(): Promise<MonitoringSiteFeatureCollection | null> {
    try {
      const res = await fetch(`${getApiUrl()}/v1/sites`, { cache: "no-store" });
      if (!res.ok) return null;
      return (await res.json()) as MonitoringSiteFeatureCollection;
    } catch {
      return null;
    }
  },

  async fetchSiteSources(siteId: string): Promise<MonitoringSiteSourceList | null> {
    try {
      const res = await fetch(`${getApiUrl()}/v1/sites/${siteId}/sources`, { cache: "no-store" });
      if (!res.ok) return null;
      return (await res.json()) as MonitoringSiteSourceList;
    } catch {
      return null;
    }
  },

  // Metadata only -- this never fetches or displays satellite imagery, only
  // the catalog of scene records (see docs/satellite-catalog.md).
  async fetchSiteScenes(siteId: string): Promise<SatelliteSceneList | null> {
    try {
      const res = await fetch(`${getApiUrl()}/v1/sites/${siteId}/scenes?limit=100`, {
        cache: "no-store",
      });
      if (!res.ok) return null;
      return (await res.json()) as SatelliteSceneList;
    } catch {
      return null;
    }
  },

  // Quality assessment only (Milestone 5B-1) -- AOI-level SCL cloud/shadow/
  // snow obstruction statistics, never imagery or an environmental/risk
  // conclusion. See docs/scene-quality-assessment.md.
  async fetchSiteSceneQualitySummary(siteId: string): Promise<SceneQualitySummary | null> {
    try {
      const res = await fetch(`${getApiUrl()}/v1/sites/${siteId}/scene-quality-summary`, {
        cache: "no-store",
      });
      if (!res.ok) return null;
      return (await res.json()) as SceneQualitySummary;
    } catch {
      return null;
    }
  },

  // Persisted exploratory spectral comparisons (Milestone 5C-2) --
  // descriptive statistics and derived-preview metadata only, never a
  // pollution/leakage/stability/safety conclusion. See
  // docs/spectral-comparison.md.
  async fetchSiteSpectralComparisons(siteId: string): Promise<SpectralComparisonRunList | null> {
    try {
      const res = await fetch(`${getApiUrl()}/v1/sites/${siteId}/spectral-comparisons`, {
        cache: "no-store",
      });
      if (!res.ok) return null;
      return (await res.json()) as SpectralComparisonRunList;
    } catch {
      return null;
    }
  },

  async fetchSpectralComparisonArtifacts(
    runId: string
  ): Promise<SpectralComparisonArtifactList | null> {
    try {
      const res = await fetch(`${getApiUrl()}/v1/spectral-comparisons/${runId}/artifacts`, {
        cache: "no-store",
      });
      if (!res.ok) return null;
      return (await res.json()) as SpectralComparisonArtifactList;
    } catch {
      return null;
    }
  },

  // Builds the direct image URL for one artifact -- the browser fetches
  // this itself (as an <img src>), so it's a plain URL, not something this
  // function fetches on the caller's behalf.
  spectralArtifactContentUrl(artifactId: string): string {
    return `${getApiUrl()}/v1/spectral-artifacts/${artifactId}/content`;
  },
};
