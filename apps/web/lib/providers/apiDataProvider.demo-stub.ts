import type { DataProvider } from "./types";

// Build-time stand-in for apiDataProvider.ts in static demo builds
// (STATIC_EXPORT=1 swaps this in via a webpack alias -- see
// next.config.js). The real module's implementation, and its
// "http://localhost:8000" default, must never ship in the demo bundle at
// all: lib/api.ts only selects the API-mode branch when
// NEXT_PUBLIC_DEMO_MODE !== "static", which this build never sets, so
// nothing here is ever actually called. See
// docs/deployment/free-cloudflare-pages.md and
// scripts/security-scan-static-output.mjs, which checks the built output
// never contains that string.
function unreachable(): never {
  throw new Error("apiDataProvider is not available in a static demo build");
}

export function getApiUrl(): string {
  return unreachable();
}

export const apiDataProvider: DataProvider = {
  fetchHealth: unreachable,
  fetchReady: unreachable,
  fetchSites: unreachable,
  fetchSiteSources: unreachable,
  fetchSiteScenes: unreachable,
  fetchSiteSceneQualitySummary: unreachable,
  fetchSiteSpectralComparisons: unreachable,
  fetchSpectralComparisonArtifacts: unreachable,
  spectralArtifactContentUrl: unreachable,
};
