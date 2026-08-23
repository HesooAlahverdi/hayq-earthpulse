import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DataProvider } from "./types";

// The real, frozen snapshot this milestone ships (Milestone 6A-Free) --
// testing against the actual file, not a hand-written fixture, is what
// proves the static provider produces the same presentation data as the
// approved API responses it was generated from (see
// scripts/build-demo-snapshot.mjs and scripts/validate-demo-snapshot.mjs).
const snapshotPath = path.resolve(import.meta.dirname, "../../public/demo/data/snapshot.json");
const realSnapshot = JSON.parse(readFileSync(snapshotPath, "utf-8"));
const SITE_ID = realSnapshot.site.id;
const RUN_ID = realSnapshot.spectralComparisonRun.id;

function mockFetch(body: unknown) {
  return vi.fn().mockResolvedValue({
    ok: true,
    json: () => Promise.resolve(body),
  });
}

// The provider caches its snapshot fetch at module scope (load once per
// page load, see staticSnapshotDataProvider.ts), so each test needs its
// own fresh module instance -- otherwise an earlier test's cached
// snapshotPromise would silently serve later tests' assertions.
async function freshProvider(): Promise<DataProvider> {
  vi.resetModules();
  const mod = await import("./staticSnapshotDataProvider");
  return mod.staticSnapshotDataProvider;
}

describe("staticSnapshotDataProvider", () => {
  beforeEach(() => {
    global.fetch = mockFetch(realSnapshot);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("never calls any HAYQ API endpoint or localhost:8000 -- only the bundled snapshot.json", async () => {
    const provider = await freshProvider();
    await provider.fetchSites();
    await provider.fetchSiteSources(SITE_ID);
    await provider.fetchSiteScenes(SITE_ID);

    const calledUrls = vi.mocked(global.fetch).mock.calls.map((call) => String(call[0]));
    expect(calledUrls.length).toBeGreaterThan(0);
    for (const url of calledUrls) {
      expect(url).toBe("/demo/data/snapshot.json");
      expect(url).not.toContain("localhost");
      expect(url).not.toContain("/v1/");
    }
  });

  it("caches the snapshot -- repeated calls fetch snapshot.json only once", async () => {
    const provider = await freshProvider();
    await provider.fetchSites();
    await provider.fetchSiteSources(SITE_ID);
    await provider.fetchSiteScenes(SITE_ID);
    await provider.fetchSiteSceneQualitySummary(SITE_ID);

    expect(global.fetch).toHaveBeenCalledTimes(1);
  });

  it("fetchSites returns the approved Artsvanik feature exactly as captured from the API", async () => {
    const provider = await freshProvider();
    const result = await provider.fetchSites();
    expect(result?.type).toBe("FeatureCollection");
    expect(result?.features).toHaveLength(1);
    expect(result?.features[0]).toEqual(realSnapshot.site);
    expect(result?.features[0].properties.slug).toBe("artsvanik-tailings-storage-facility");
    expect(result?.features[0].properties.data_quality).toBe("provisional");
  });

  it("fetchSiteSources returns exactly the 2 approved source citations with public URLs", async () => {
    const provider = await freshProvider();
    const result = await provider.fetchSiteSources(SITE_ID);
    expect(result?.sources).toHaveLength(2);
    for (const source of result?.sources ?? []) {
      expect(source.data_source.source_url).toMatch(/^https:\/\//);
    }
  });

  it("fetchSiteScenes returns exactly the 14 approved scene summaries", async () => {
    const provider = await freshProvider();
    const result = await provider.fetchSiteScenes(SITE_ID);
    expect(result?.scenes).toHaveLength(14);
    expect(result?.total).toBe(14);
  });

  it("fetchSiteSceneQualitySummary returns exactly the 3 approved quality assessments", async () => {
    const provider = await freshProvider();
    const result = await provider.fetchSiteSceneQualitySummary(SITE_ID);
    expect(result?.assessments).toHaveLength(3);
  });

  it("fetchSiteSpectralComparisons returns exactly the 1 completed comparison run", async () => {
    const provider = await freshProvider();
    const result = await provider.fetchSiteSpectralComparisons(SITE_ID);
    expect(result?.runs).toHaveLength(1);
    expect(result?.runs[0].status).toBe("completed");
  });

  it("fetchSpectralComparisonArtifacts returns exactly the 20 approved artifacts", async () => {
    const provider = await freshProvider();
    const result = await provider.fetchSpectralComparisonArtifacts(RUN_ID);
    expect(result?.artifacts).toHaveLength(20);
  });

  it("returns null for an unknown site or run id instead of throwing", async () => {
    const provider = await freshProvider();
    expect(await provider.fetchSiteSources("not-a-real-id")).toBeNull();
    expect(await provider.fetchSpectralComparisonArtifacts("not-a-real-id")).toBeNull();
  });

  it("spectralArtifactContentUrl resolves to a registered static PNG under /demo/artifacts, no local path", async () => {
    const provider = await freshProvider();
    const artifactId = realSnapshot.spectralComparisonArtifacts[0].id;
    const url = provider.spectralArtifactContentUrl(artifactId);
    expect(url).toBe(`/demo/artifacts/${artifactId}.png`);
    expect(url).not.toMatch(/^[A-Za-z]:\\/);
    expect(url).not.toContain("localhost");
  });

  it("fetchHealth and fetchReady never fetch -- static mode has no backend to poll", async () => {
    const provider = await freshProvider();
    expect(await provider.fetchHealth()).toBeNull();
    expect(await provider.fetchReady()).toBeNull();
    expect(global.fetch).not.toHaveBeenCalled();
  });
});
