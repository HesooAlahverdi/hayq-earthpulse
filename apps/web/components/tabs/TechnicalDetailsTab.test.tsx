import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import type {
  SatelliteSceneList,
  SatelliteSceneRead,
  SpectralComparisonRunList,
  SpectralComparisonRunRead,
} from "@/lib/types";

import TechnicalDetailsTab from "./TechnicalDetailsTab";

vi.mock("@/lib/api", () => ({
  fetchSiteSpectralComparisons: vi.fn(),
  fetchSiteScenes: vi.fn(),
  fetchSiteSceneQualitySummary: vi.fn(),
}));

function makeScene(overrides: Partial<SatelliteSceneRead> = {}): SatelliteSceneRead {
  return {
    id: "scene-before",
    provider: "copernicus",
    collection: "sentinel-2-l2a",
    external_item_id: "S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207",
    platform: "sentinel-2a",
    constellation: "sentinel-2",
    acquisition_datetime: "2026-07-26T07:58:11Z",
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

function makeRun(overrides: Partial<SpectralComparisonRunRead> = {}): SpectralComparisonRunRead {
  return {
    id: "run-1",
    monitoring_site_id: "site-1",
    before_scene_id: "scene-before",
    after_scene_id: "scene-after",
    control_scene_id: null,
    algorithm_name: "Sentinel-2 L2A NDVI/NDWI/MNDWI/NDMI/NBR exploratory spectral comparison",
    algorithm_version: "5C-1.0",
    aoi_label: "5.0km search AOI around site point (not a facility boundary)",
    target_resolution_m: 20,
    mask_definition: { cloud_shadow: [3], high_cloud: [9] },
    band_definitions: {
      B02: { description: "blue", resample_method: "bilinear", native_resolution_m: 10 },
      SCL: { description: "scene classification layer", resample_method: "nearest", native_resolution_m: 20 },
    },
    processing_parameters: {
      target_crs: "EPSG:32638",
      source_crs: "EPSG:32638",
      aoi_pixel_inclusion_rule: "pixel_center_within_aoi_polygon",
      grid: { width: 501, height: 501, resolution_m: 20 },
      reflectance_scaling: {
        before: { B02: { scale: 0.0001, offset: -0.1, source: "baseline_derived_offset" } },
        after: { B02: { scale: 0.0001, offset: -0.1, source: "baseline_derived_offset" } },
      },
    },
    status: "completed",
    result_summary: {
      indices: {},
      valid_pixel_stats: {
        square_grid_pixel_count: 251001,
        circular_aoi_pixel_count: 196261,
        before_valid_count: 196261,
        after_valid_count: 196261,
        intersection_valid_count: 196261,
      },
      aoi_disclaimer: "This AOI is not the facility boundary, impact zone, or risk zone.",
      no_environmental_conclusion_disclaimer: "n/a",
      scientific_limitations: ["SCL is Sen2Cor's own algorithmic classification, not ground truth."],
      before_acquisition_datetime: "2026-07-26T07:58:11Z",
      after_acquisition_datetime: "2026-08-08T07:46:09Z",
    },
    bytes_read: 32877366,
    started_at: "2026-07-26T07:58:11Z",
    completed_at: "2026-08-08T07:46:09Z",
    error_message: null,
    ...overrides,
  };
}

function mockData(run: SpectralComparisonRunRead | null, scenes: SatelliteSceneRead[]) {
  const runList: SpectralComparisonRunList = {
    monitoring_site_id: "site-1",
    runs: run ? [run] : [],
  };
  const sceneList: SatelliteSceneList = {
    monitoring_site_id: "site-1",
    total: scenes.length,
    limit: 100,
    offset: 0,
    scenes,
  };
  vi.mocked(api.fetchSiteSpectralComparisons).mockResolvedValue(runList);
  vi.mocked(api.fetchSiteScenes).mockResolvedValue(sceneList);
  vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(null);
}

describe("TechnicalDetailsTab", () => {
  it("shows a loading hint before the fetch resolves", () => {
    vi.mocked(api.fetchSiteSpectralComparisons).mockReturnValue(new Promise(() => {}));
    vi.mocked(api.fetchSiteScenes).mockReturnValue(new Promise(() => {}));
    vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(null);

    render(<TechnicalDetailsTab siteId="site-1" />);

    expect(screen.getByText(/loading technical details/i)).toBeInTheDocument();
  });

  it("shows the before/after scene IDs, acquisition times, and relative orbit", async () => {
    const before = makeScene({ id: "scene-before" });
    const after = makeScene({
      id: "scene-after",
      external_item_id: "S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644",
      acquisition_datetime: "2026-08-08T07:46:09Z",
    });
    mockData(makeRun(), [before, after]);

    render(<TechnicalDetailsTab siteId="site-1" />);

    await waitFor(() =>
      expect(
        screen.getByText("S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207")
      ).toBeInTheDocument()
    );
    expect(
      screen.getByText("S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644")
    ).toBeInTheDocument();
    expect(screen.getAllByText("135").length).toBeGreaterThan(0);
  });

  it("shows resolution, CRS, and both square-grid and circular-AOI pixel counts", async () => {
    mockData(makeRun(), [makeScene()]);

    render(<TechnicalDetailsTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByText(/20 m resolution, EPSG:32638/)).toBeInTheDocument());
    expect(screen.getAllByText(/196,261/).length).toBeGreaterThan(0);
    expect(screen.getByText(/251,001/)).toBeInTheDocument();
  });

  it("shows the mask definition, band definitions, and reflectance scaling tables", async () => {
    mockData(makeRun(), [makeScene()]);

    render(<TechnicalDetailsTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByText("cloud shadow")).toBeInTheDocument());
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("blue")).toBeInTheDocument();
    expect(screen.getByText("baseline_derived_offset")).toBeInTheDocument();
  });

  it("shows scientific limitations and the algorithm/version", async () => {
    mockData(makeRun(), [makeScene()]);

    render(<TechnicalDetailsTab siteId="site-1" />);

    await waitFor(() =>
      expect(
        screen.getByText("SCL is Sen2Cor's own algorithmic classification, not ground truth.")
      ).toBeInTheDocument()
    );
    expect(screen.getByText(/v5C-1\.0/)).toBeInTheDocument();
  });
});
