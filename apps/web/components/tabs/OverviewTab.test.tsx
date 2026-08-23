import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import type {
  MonitoringSiteFeature,
  SatelliteSceneList,
  SatelliteSceneRead,
  SceneQualitySummary,
} from "@/lib/types";

import OverviewTab from "./OverviewTab";

vi.mock("@/lib/api", () => ({
  fetchSiteScenes: vi.fn(),
  fetchSiteSceneQualitySummary: vi.fn(),
}));

function makeArtsvanik(
  overrides: Partial<MonitoringSiteFeature["properties"]> = {}
): MonitoringSiteFeature {
  return {
    type: "Feature",
    id: "site-1",
    geometry: { type: "Point", coordinates: [46.460532, 39.212288] },
    properties: {
      name: "Artsvanik Tailings Storage Facility",
      slug: "artsvanik-tailings-storage-facility",
      site_type: "tailings_facility",
      operational_status: "active",
      marz: "Syunik",
      municipality: "Kapan",
      boundary: null,
      source_name: null,
      source_url: null,
      data_quality: "provisional",
      supporting_source_count: 2,
      last_verified_at: null,
      is_demo: false,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
      ...overrides,
    },
  };
}

function makeScene(overrides: Partial<SatelliteSceneRead> = {}): SatelliteSceneRead {
  return {
    id: "scene-1",
    provider: "copernicus",
    collection: "sentinel-2-l2a",
    external_item_id: "S2A_MSIL2A_...",
    platform: "sentinel-2a",
    constellation: "sentinel-2",
    acquisition_datetime: "2026-08-08T07:46:09Z",
    bbox: [46.35, 39.1, 46.57, 39.32],
    cloud_cover: 5,
    orbit_direction: "descending",
    relative_orbit: 135,
    processing_level: "L2A",
    asset_names: ["B04"],
    source_url: null,
    discovered_at: "2026-08-22T00:00:00Z",
    checksum: "a".repeat(64),
    suitable_for_analysis: true,
    ...overrides,
  };
}

function makeScenes(count: number): SatelliteSceneRead[] {
  return Array.from({ length: count }, (_, i) => makeScene({ id: `scene-${i}` }));
}

function makeSummary(overrides: Partial<SceneQualitySummary> = {}): SceneQualitySummary {
  return {
    monitoring_site_id: "site-1",
    aoi_label: "5.0km search AOI around site point (not a facility boundary)",
    total_catalogued_scenes: 14,
    assessed_scene_count: 3,
    technically_suitable_count: 3,
    unassessed_scene_count: 11,
    failed_count: 0,
    latest_assessed_acquisition: "2026-08-08T07:46:09Z",
    best_scene_id: "scene-1",
    best_clear_observation_fraction: 0.97,
    assessments: [],
    ...overrides,
  };
}

function mockOverviewData(scenes: SatelliteSceneRead[], summary: SceneQualitySummary) {
  const sceneList: SatelliteSceneList = {
    monitoring_site_id: "site-1",
    total: scenes.length,
    limit: 100,
    offset: 0,
    scenes,
  };
  vi.mocked(api.fetchSiteScenes).mockResolvedValue(sceneList);
  vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(summary);
}

describe("OverviewTab", () => {
  it("shows the pilot and provisional-data badges", async () => {
    mockOverviewData(makeScenes(14), makeSummary());
    render(<OverviewTab siteId="site-1" site={makeArtsvanik()} />);

    expect(screen.getByText("Pilot monitoring site")).toBeInTheDocument();
    expect(screen.getByText("Provisional data")).toBeInTheDocument();
  });

  it("shows location, coordinate caveat, operational status, and evidence count", async () => {
    mockOverviewData(makeScenes(14), makeSummary());
    render(<OverviewTab siteId="site-1" site={makeArtsvanik()} />);

    expect(screen.getByText("Syunik, Armenia")).toBeInTheDocument();
    expect(screen.getByText(/Approximate dam-toe location/)).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("2 supporting sources")).toBeInTheDocument();
  });

  it("shows the exact 14/3/3 satellite coverage counts and the latest observation date", async () => {
    const scenes = makeScenes(14);
    mockOverviewData(scenes, makeSummary());
    render(<OverviewTab siteId="site-1" site={makeArtsvanik()} />);

    await waitFor(() => expect(screen.getByText("14 catalogued scenes")).toBeInTheDocument());
    expect(screen.getByText("3 of 14 scenes quality-assessed")).toBeInTheDocument();
    expect(screen.getByText("3 technically suitable for optical analysis")).toBeInTheDocument();
    expect(screen.getByText(/Latest observation:.*2026/)).toBeInTheDocument();
  });

  it("shows the exact required proof-of-concept message", async () => {
    mockOverviewData(makeScenes(14), makeSummary());
    render(<OverviewTab siteId="site-1" site={makeArtsvanik()} />);

    expect(
      screen.getByText(
        "Artsvanik is the first proof-of-concept site demonstrating the complete " +
          "monitoring workflow. The same architecture can be expanded nationally " +
          "when authoritative datasets become available."
      )
    ).toBeInTheDocument();
  });

  it("lists the national expansion domains, clearly labeled as future capabilities", async () => {
    mockOverviewData(makeScenes(14), makeSummary());
    render(<OverviewTab siteId="site-1" site={makeArtsvanik()} />);

    expect(screen.getByText("National expansion potential")).toBeInTheDocument();
    expect(screen.getByText(/Future capabilities/)).toBeInTheDocument();
    expect(screen.getByText(/not currently loaded national monitoring data/)).toBeInTheDocument();
    expect(screen.getByText("Tailings facilities and mines")).toBeInTheDocument();
    expect(screen.getByText("Rivers and watersheds")).toBeInTheDocument();
    expect(screen.getByText("Lake Sevan and other lakes")).toBeInTheDocument();
    expect(screen.getByText("Landfills")).toBeInTheDocument();
    expect(screen.getByText("Forests and protected areas")).toBeInTheDocument();
    expect(screen.getByText("Air, water, and soil monitoring stations")).toBeInTheDocument();
  });

  it("never claims national monitoring is currently active", async () => {
    mockOverviewData(makeScenes(14), makeSummary());
    render(<OverviewTab siteId="site-1" site={makeArtsvanik()} />);

    await waitFor(() => expect(screen.getByText("14 catalogued scenes")).toBeInTheDocument());
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/national monitoring currently active/i);
  });
});
