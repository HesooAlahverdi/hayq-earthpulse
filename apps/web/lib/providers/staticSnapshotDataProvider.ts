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
import type { DemoSnapshot } from "./snapshotTypes";
import type { DataProvider } from "./types";

const SNAPSHOT_URL = "/demo/data/snapshot.json";
const ARTIFACTS_BASE_URL = "/demo/artifacts";

// Loaded once per page load and reused by every method below -- static
// mode never re-fetches or polls, unlike the full-stack API client.
let snapshotPromise: Promise<DemoSnapshot | null> | null = null;

async function loadSnapshot(): Promise<DemoSnapshot | null> {
  if (!snapshotPromise) {
    snapshotPromise = fetch(SNAPSHOT_URL, { cache: "force-cache" })
      .then((res) => (res.ok ? (res.json() as Promise<DemoSnapshot>) : null))
      .catch(() => null);
  }
  return snapshotPromise;
}

// Static demo mode (Milestone 6A-Free): a read-only, immutable
// proof-of-concept snapshot for hosting on Cloudflare Pages free tier. No
// method here ever calls localhost:8000 or any HAYQ API endpoint -- every
// response is read from the single bundled snapshot.json plus the
// pre-registered PNGs under public/demo/artifacts/. See
// docs/deployment/free-cloudflare-pages.md.
export const staticSnapshotDataProvider: DataProvider = {
  // No live backend exists in static mode, so there is nothing to poll;
  // the app shell (Dashboard.tsx) shows the static-demo banner instead of
  // the backend status indicator and never calls these.
  async fetchHealth(): Promise<HealthResponse | null> {
    return null;
  },

  async fetchReady(): Promise<ReadyResponse | null> {
    return null;
  },

  async fetchSites(): Promise<MonitoringSiteFeatureCollection | null> {
    const snapshot = await loadSnapshot();
    if (!snapshot) return null;
    return { type: "FeatureCollection", features: [snapshot.site] };
  },

  async fetchSiteSources(siteId: string): Promise<MonitoringSiteSourceList | null> {
    const snapshot = await loadSnapshot();
    if (!snapshot || snapshot.site.id !== siteId) return null;
    return { monitoring_site_id: siteId, sources: snapshot.sources };
  },

  async fetchSiteScenes(siteId: string): Promise<SatelliteSceneList | null> {
    const snapshot = await loadSnapshot();
    if (!snapshot || snapshot.site.id !== siteId) return null;
    return {
      monitoring_site_id: siteId,
      total: snapshot.scenes.length,
      limit: snapshot.scenes.length,
      offset: 0,
      scenes: snapshot.scenes,
    };
  },

  async fetchSiteSceneQualitySummary(siteId: string): Promise<SceneQualitySummary | null> {
    const snapshot = await loadSnapshot();
    if (!snapshot || snapshot.site.id !== siteId) return null;
    return snapshot.sceneQualitySummary;
  },

  async fetchSiteSpectralComparisons(siteId: string): Promise<SpectralComparisonRunList | null> {
    const snapshot = await loadSnapshot();
    if (!snapshot || snapshot.site.id !== siteId) return null;
    return { monitoring_site_id: siteId, runs: [snapshot.spectralComparisonRun] };
  },

  async fetchSpectralComparisonArtifacts(
    runId: string
  ): Promise<SpectralComparisonArtifactList | null> {
    const snapshot = await loadSnapshot();
    if (!snapshot || snapshot.spectralComparisonRun.id !== runId) return null;
    return { comparison_run_id: runId, artifacts: snapshot.spectralComparisonArtifacts };
  },

  // The pre-registered static PNG -- never a fetch on the caller's behalf,
  // matching the API provider's own contract (see apiDataProvider.ts).
  spectralArtifactContentUrl(artifactId: string): string {
    return `${ARTIFACTS_BASE_URL}/${artifactId}.png`;
  },
};
