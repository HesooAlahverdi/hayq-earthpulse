import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import type {
  SatelliteSceneList,
  SatelliteSceneRead,
  SceneQualityAssessmentRead,
  SceneQualitySummary,
} from "@/lib/types";

import SatelliteObservations from "./SatelliteObservations";

vi.mock("@/lib/api", () => ({
  fetchSiteScenes: vi.fn(),
  fetchSiteSceneQualitySummary: vi.fn(),
}));

function makeScene(overrides: Partial<SatelliteSceneRead> = {}): SatelliteSceneRead {
  return {
    id: "scene-1",
    provider: "copernicus",
    collection: "sentinel-2-l2a",
    external_item_id: "S2A_MSIL2A_...",
    platform: "sentinel-2a",
    constellation: "sentinel-2",
    acquisition_datetime: "2026-08-10T07:36:21Z",
    bbox: [46.35, 39.1, 46.57, 39.32],
    cloud_cover: 12.4,
    orbit_direction: "descending",
    relative_orbit: 92,
    processing_level: "L2A",
    asset_names: ["B04", "B08"],
    source_url: "https://example.test/items/1",
    discovered_at: "2026-08-22T00:00:00Z",
    checksum: "a".repeat(64),
    suitable_for_analysis: null,
    ...overrides,
  };
}

function makeAssessment(overrides: Partial<SceneQualityAssessmentRead> = {}): SceneQualityAssessmentRead {
  return {
    id: "assessment-1",
    monitoring_site_id: "site-1",
    satellite_scene_id: "scene-1",
    assessment_type: "sentinel2_scl_aoi_cloud_obstruction",
    algorithm_name: "Sen2Cor Scene Classification (SCL)",
    algorithm_version: "05.12",
    aoi_label: "5.0km search AOI around site point (not a facility boundary)",
    source_provider: "planetary_computer",
    matched_provider_item_id: "pc-item-1",
    match_method: "acquisition_datetime+mgrs_tile+platform+spatial_intersection",
    match_confidence: "unambiguous",
    scl_asset_url: "https://example.test/scl.tif",
    total_pixels: 1000,
    valid_pixels: 950,
    class_counts: {},
    no_data_fraction: 0.05,
    cloud_shadow_fraction: 0.0,
    medium_cloud_fraction: 0.03,
    high_cloud_fraction: 0.0,
    cirrus_fraction: 0.0,
    snow_ice_fraction: 0.0,
    combined_obstructed_fraction: 0.03,
    clear_observation_fraction: 0.97,
    bytes_read: 12345,
    status: "completed",
    error_message: null,
    assessed_at: "2026-08-08T07:46:09Z",
    ...overrides,
  };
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
    assessments: [makeAssessment()],
    ...overrides,
  };
}

function mockNoQualitySummary() {
  vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(null);
}

describe("SatelliteObservations", () => {
  it("renders nothing when no site is selected", () => {
    const { container } = render(<SatelliteObservations siteId={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows a loading hint before the fetch resolves", () => {
    vi.mocked(api.fetchSiteScenes).mockReturnValue(new Promise(() => {}));
    mockNoQualitySummary();

    render(<SatelliteObservations siteId="site-1" />);

    expect(screen.getByText(/loading satellite scene catalog/i)).toBeInTheDocument();
  });

  it("shows an empty state when the site has no catalogued scenes", async () => {
    const empty: SatelliteSceneList = {
      monitoring_site_id: "site-1",
      total: 0,
      limit: 100,
      offset: 0,
      scenes: [],
    };
    vi.mocked(api.fetchSiteScenes).mockResolvedValue(empty);
    mockNoQualitySummary();

    render(<SatelliteObservations siteId="site-1" />);

    await waitFor(() =>
      expect(
        screen.getByText("No satellite scenes catalogued yet for this site.")
      ).toBeInTheDocument()
    );
  });

  it("summarizes count, latest acquisition, collection/platform, cloud cover, and provider", async () => {
    const older = makeScene({ id: "older", acquisition_datetime: "2026-08-01T00:00:00Z" });
    const newer = makeScene({
      id: "newer",
      acquisition_datetime: "2026-08-15T00:00:00Z",
      cloud_cover: 3.1,
      platform: "sentinel-2b",
    });
    const result: SatelliteSceneList = {
      monitoring_site_id: "site-1",
      total: 2,
      limit: 100,
      offset: 0,
      scenes: [older, newer],
    };
    vi.mocked(api.fetchSiteScenes).mockResolvedValue(result);
    mockNoQualitySummary();

    render(<SatelliteObservations siteId="site-1" />);

    await waitFor(() => expect(screen.getByText("2 catalogued scenes")).toBeInTheDocument());
    expect(screen.getByText(/Latest acquisition:.*2026/)).toBeInTheDocument();
    expect(screen.getByText("sentinel-2-l2a · sentinel-2b")).toBeInTheDocument();
    expect(screen.getByText("Provider scene cloud cover: 3.1%")).toBeInTheDocument();
    expect(screen.getByText("Source: Copernicus Data Space Ecosystem")).toBeInTheDocument();
    expect(screen.getByText("Analysis suitability not assessed")).toBeInTheDocument();
  });

  it("does not show an AOI obstruction line when no quality assessment exists yet", async () => {
    const scene = makeScene({ id: "scene-1" });
    const result: SatelliteSceneList = {
      monitoring_site_id: "site-1",
      total: 1,
      limit: 100,
      offset: 0,
      scenes: [scene],
    };
    vi.mocked(api.fetchSiteScenes).mockResolvedValue(result);
    mockNoQualitySummary();

    render(<SatelliteObservations siteId="site-1" />);

    await waitFor(() => expect(screen.getByText("1 catalogued scene")).toBeInTheDocument());
    expect(screen.queryByText(/AOI cloud obstruction/)).not.toBeInTheDocument();
    // Still distinguishes the provider figure even with no AOI data yet.
    expect(screen.getByText(/Provider scene cloud cover/)).toBeInTheDocument();
  });

  it("shows AOI cloud obstruction distinctly from provider scene cloud cover once assessed", async () => {
    const scene = makeScene({ id: "scene-1", cloud_cover: 40.4 });
    const sceneList: SatelliteSceneList = {
      monitoring_site_id: "site-1",
      total: 1,
      limit: 100,
      offset: 0,
      scenes: [scene],
    };
    const summary = makeSummary({
      assessments: [
        makeAssessment({ satellite_scene_id: "scene-1", combined_obstructed_fraction: 0.03 }),
      ],
    });
    vi.mocked(api.fetchSiteScenes).mockResolvedValue(sceneList);
    vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(summary);

    render(<SatelliteObservations siteId="site-1" />);

    await waitFor(() =>
      expect(screen.getByText("Provider scene cloud cover: 40.4%")).toBeInTheDocument()
    );
    expect(screen.getByText("AOI cloud obstruction: 3.0%")).toBeInTheDocument();
  });

  it("shows assessed/suitable coverage, clear-observation %, date, algorithm, and the screening disclaimer", async () => {
    const scene = makeScene({ id: "scene-1" });
    const sceneList: SatelliteSceneList = {
      monitoring_site_id: "site-1",
      total: 1,
      limit: 100,
      offset: 0,
      scenes: [scene],
    };
    const summary = makeSummary({
      assessments: [makeAssessment({ satellite_scene_id: "scene-1" })],
    });
    vi.mocked(api.fetchSiteScenes).mockResolvedValue(sceneList);
    vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(summary);

    render(<SatelliteObservations siteId="site-1" />);

    await waitFor(() =>
      expect(screen.getByText("3 of 14 scenes quality-assessed")).toBeInTheDocument()
    );
    expect(screen.getByText("3 technically suitable for optical analysis")).toBeInTheDocument();
    expect(screen.getByText("AOI clear-observation: 97.0%")).toBeInTheDocument();
    expect(screen.getByText(/Assessed.*2026/)).toBeInTheDocument();
    expect(screen.getByText("Sen2Cor Scene Classification (SCL) v05.12")).toBeInTheDocument();
    expect(
      screen.getByText("Technical screening only — not an environmental conclusion")
    ).toBeInTheDocument();
  });

  it("does not show assessment coverage when nothing has been assessed yet", async () => {
    const scene = makeScene({ id: "scene-1" });
    const sceneList: SatelliteSceneList = {
      monitoring_site_id: "site-1",
      total: 1,
      limit: 100,
      offset: 0,
      scenes: [scene],
    };
    vi.mocked(api.fetchSiteScenes).mockResolvedValue(sceneList);
    vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(
      makeSummary({ assessed_scene_count: 0, technically_suitable_count: 0, assessments: [] })
    );

    render(<SatelliteObservations siteId="site-1" />);

    await waitFor(() => expect(screen.getByText("1 catalogued scene")).toBeInTheDocument());
    expect(screen.queryByText(/scenes quality-assessed/)).not.toBeInTheDocument();
    expect(
      screen.queryByText("Technical screening only — not an environmental conclusion")
    ).not.toBeInTheDocument();
  });

  it("never renders imagery, anomaly/event/pollution/deformation language, or a safety/risk verdict", async () => {
    const scene = makeScene({ id: "scene-1" });
    const result: SatelliteSceneList = {
      monitoring_site_id: "site-1",
      total: 1,
      limit: 100,
      offset: 0,
      scenes: [scene],
    };
    vi.mocked(api.fetchSiteScenes).mockResolvedValue(result);
    vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(
      makeSummary({ assessments: [makeAssessment({ satellite_scene_id: "scene-1" })] })
    );

    render(<SatelliteObservations siteId="site-1" />);

    await waitFor(() => expect(screen.getByText("1 catalogued scene")).toBeInTheDocument());
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.queryByText(/anomaly/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/event/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/pollution/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/deformation/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/environmental change/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/\bsafe\b/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/unsafe/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/\blow risk\b|\bhigh risk\b/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/\bstable\b|\bunstable\b/i)).not.toBeInTheDocument();
  });
});
