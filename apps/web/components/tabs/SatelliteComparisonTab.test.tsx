import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import type {
  SpectralComparisonArtifactList,
  SpectralComparisonArtifactRead,
  SpectralComparisonRunList,
  SpectralComparisonRunRead,
  SpectralIndexComparison,
} from "@/lib/types";

import SatelliteComparisonTab from "./SatelliteComparisonTab";

vi.mock("@/lib/api", () => ({
  fetchSiteSpectralComparisons: vi.fn(),
  fetchSpectralComparisonArtifacts: vi.fn(),
  spectralArtifactContentUrl: (id: string) => `https://example.test/v1/spectral-artifacts/${id}/content`,
}));

function makeIndexResult(overrides: Partial<SpectralIndexComparison> = {}): SpectralIndexComparison {
  return {
    name: "NDVI",
    formula: "(B08 - B04) / (B08 + B04)",
    before: { valid_pixel_count: 196261, median: 0.5709147, mean: 0.55, std: 0.24, p5: 0.08, p25: 0.4, p75: 0.78, p95: 0.85 },
    after: { valid_pixel_count: 196261, median: 0.5006039, mean: 0.51, std: 0.24, p5: 0.08, p25: 0.34, p75: 0.74, p95: 0.82 },
    median_difference: -0.0703108,
    robust_effect_size: -0.2479,
    label: "observed spectral differences within the exploratory search AOI",
    denominator_zero_count_before: 0,
    denominator_zero_count_after: 0,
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
    mask_definition: {},
    band_definitions: {},
    processing_parameters: { target_crs: "EPSG:32638", aoi_pixel_inclusion_rule: "pixel_center_within_aoi_polygon" },
    status: "completed",
    result_summary: {
      indices: { NDVI: makeIndexResult() },
      valid_pixel_stats: {
        square_grid_pixel_count: 251001,
        circular_aoi_pixel_count: 196261,
        before_valid_count: 196261,
        after_valid_count: 196261,
        intersection_valid_count: 196261,
      },
      aoi_disclaimer: "This AOI is not the facility boundary, impact zone, or risk zone.",
      no_environmental_conclusion_disclaimer:
        "These results do not establish pollution, leakage, structural instability, " +
        "environmental damage, or safety conditions.",
      scientific_limitations: [
        "SCL is Sen2Cor's own algorithmic classification, not ground truth.",
      ],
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

function makeArtifact(
  overrides: Partial<SpectralComparisonArtifactRead> = {}
): SpectralComparisonArtifactRead {
  return {
    id: "artifact-1",
    comparison_run_id: "run-1",
    artifact_type: "before_rgb",
    media_type: "image/png",
    sha256: "a".repeat(64),
    width: 501,
    height: 655,
    file_size_bytes: 560020,
    created_at: "2026-08-23T12:05:00Z",
    ...overrides,
  };
}

const ALL_ARTIFACT_TYPES = [
  "before_rgb",
  "after_rgb",
  "before_false_color",
  "after_false_color",
  "valid_pixel_mask",
  "index_ndvi_before",
  "index_ndvi_after",
  "index_ndvi_difference",
];

function makeAllArtifacts(runId = "run-1"): SpectralComparisonArtifactRead[] {
  return ALL_ARTIFACT_TYPES.map((artifactType, index) =>
    makeArtifact({ id: `artifact-${index}`, comparison_run_id: runId, artifact_type: artifactType })
  );
}

function mockRunAndArtifacts(run: SpectralComparisonRunRead, artifacts: SpectralComparisonArtifactRead[]) {
  const runList: SpectralComparisonRunList = { monitoring_site_id: run.monitoring_site_id, runs: [run] };
  const artifactList: SpectralComparisonArtifactList = { comparison_run_id: run.id, artifacts };
  vi.mocked(api.fetchSiteSpectralComparisons).mockResolvedValue(runList);
  vi.mocked(api.fetchSpectralComparisonArtifacts).mockResolvedValue(artifactList);
}

describe("SatelliteComparisonTab", () => {
  it("shows a loading hint before the fetch resolves", () => {
    vi.mocked(api.fetchSiteSpectralComparisons).mockReturnValue(new Promise(() => {}));

    render(<SatelliteComparisonTab siteId="site-1" />);

    expect(screen.getByText(/loading exploratory spectral comparison/i)).toBeInTheDocument();
  });

  it("shows an empty state when no completed comparison has been published", async () => {
    vi.mocked(api.fetchSiteSpectralComparisons).mockResolvedValue({
      monitoring_site_id: "site-1",
      runs: [],
    });

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() =>
      expect(
        screen.getByText("No reviewed spectral comparison published yet for this site.")
      ).toBeInTheDocument()
    );
  });

  it("shows the exact BEFORE/AFTER date labels", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByText(/BEFORE — /)).toBeInTheDocument());
    expect(screen.getByText(/BEFORE — .*2026/)).toBeInTheDocument();
    expect(screen.getByText(/AFTER — .*2026/)).toBeInTheDocument();
  });

  it("shows a plain-language explanation for the selected view", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());
    const user = userEvent.setup();

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByRole("combobox")).toBeInTheDocument());
    expect(screen.getByText("Natural-color satellite view.")).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox"), "NDVI");
    expect(screen.getByText("Vegetation greenness response.")).toBeInTheDocument();
  });

  it("keeps technical statistics collapsed by default, expandable via a details toggle", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());
    const user = userEvent.setup();

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByRole("combobox")).toBeInTheDocument());
    await user.selectOptions(screen.getByRole("combobox"), "NDVI");

    const summary = screen.getByText("View technical statistics");
    const details = summary.closest("details");
    expect(details).not.toBeNull();
    expect(details).not.toHaveAttribute("open");

    await user.click(summary);

    expect(details).toHaveAttribute("open");
    const table = within(details as HTMLElement).getByRole("table");
    expect(within(table).getByText("0.5709")).toBeInTheDocument();
    expect(within(table).getByText("0.5006")).toBeInTheDocument();
    expect(within(table).getByText("-0.0703")).toBeInTheDocument();
    expect(within(table).getByText("-0.248")).toBeInTheDocument();
  });

  it("provides accessible, keyboard-operable Before/After/Difference buttons", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());
    const user = userEvent.setup();

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByRole("combobox")).toBeInTheDocument());
    await user.selectOptions(screen.getByRole("combobox"), "NDVI");

    const beforeButton = screen.getByRole("button", { name: "Before" });
    const afterButton = screen.getByRole("button", { name: "After" });
    const differenceButton = screen.getByRole("button", { name: "Difference" });

    beforeButton.focus();
    expect(beforeButton).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(beforeButton).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("slider")).toHaveValue("0");

    await user.tab();
    expect(afterButton).toHaveFocus();
    await user.keyboard(" ");
    expect(afterButton).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("slider")).toHaveValue("100");

    await user.tab();
    expect(differenceButton).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(differenceButton).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByAltText("NDVI difference, after minus before")).toBeInTheDocument();
  });

  it("disables the Difference button when no difference artifact exists for the view (RGB)", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByRole("combobox")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Difference" })).toBeDisabled();
  });

  it("renders a keyboard-focusable, enabled native range slider for before/after comparison", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByRole("slider")).toBeInTheDocument());
    const slider = screen.getByRole("slider");
    expect(slider).toHaveAttribute("type", "range");
    expect(slider).not.toBeDisabled();
    expect(slider).toHaveValue("50");

    fireEvent.change(slider, { target: { value: "80" } });
    expect(slider).toHaveValue("80");
  });

  it("shows a loading spinner then the image once it loads, or an error message if it fails", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByRole("slider")).toBeInTheDocument());

    const beforeImg = screen.getByAltText(/Before — /) as HTMLImageElement;
    expect(screen.getAllByRole("status").length).toBeGreaterThan(0);

    fireEvent.load(beforeImg);
    await waitFor(() => expect(beforeImg).toBeInTheDocument());

    const afterImg = screen.getByAltText(/After — /) as HTMLImageElement;
    fireEvent.error(afterImg);
    await waitFor(() => expect(screen.getByText("Image failed to load.")).toBeInTheDocument());
  });

  it("renders the exact required disclaimers, including the index-limitation wording, verbatim", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() =>
      expect(
        screen.getByText("Observed spectral differences within an exploratory 5 km search AOI.")
      ).toBeInTheDocument()
    );
    expect(
      screen.getByText("This AOI is not the facility boundary, impact zone, or risk zone.")
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "These results do not establish pollution, leakage, structural instability, " +
          "environmental damage, or safety conditions."
      )
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Individual indices do not independently prove pollution, leakage, " +
          "environmental damage, structural instability, or risk."
      )
    ).toBeInTheDocument();
  });

  it("never renders prohibited verdict-style labels", async () => {
    mockRunAndArtifacts(makeRun(), makeAllArtifacts());
    const user = userEvent.setup();

    render(<SatelliteComparisonTab siteId="site-1" />);

    await waitFor(() => expect(screen.getByRole("combobox")).toBeInTheDocument());
    await user.selectOptions(screen.getByRole("combobox"), "NDVI");
    await user.click(screen.getByText("View technical statistics"));

    const bodyText = document.body.textContent ?? "";
    expect(bodyText).not.toMatch(/anomaly detected/i);
    expect(bodyText).not.toMatch(/pollution detected/i);
    expect(bodyText).not.toMatch(/\bis safe\b/i);
    expect(bodyText).not.toMatch(/\bis unsafe\b/i);
    expect(bodyText).not.toMatch(/\bis stable\b/i);
    expect(bodyText).not.toMatch(/\bis unstable\b/i);
    expect(bodyText).not.toMatch(/\bhigh risk\b/i);
    expect(bodyText).not.toMatch(/\blow risk\b/i);
  });
});
