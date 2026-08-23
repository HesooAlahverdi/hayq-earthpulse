import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import type { MonitoringSiteFeature } from "@/lib/types";

import SiteDetailsDrawer from "./SiteDetailsDrawer";

vi.mock("@/lib/api", () => ({
  fetchSiteScenes: vi.fn(),
  fetchSiteSceneQualitySummary: vi.fn(),
  fetchSiteSources: vi.fn(),
  fetchSiteSpectralComparisons: vi.fn(),
  fetchSpectralComparisonArtifacts: vi.fn(),
  spectralArtifactContentUrl: (id: string) => `https://example.test/v1/spectral-artifacts/${id}/content`,
}));

function makeArtsvanik(): MonitoringSiteFeature {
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
    },
  };
}

function mockEmptyResponses() {
  vi.mocked(api.fetchSiteScenes).mockResolvedValue({
    monitoring_site_id: "site-1",
    total: 0,
    limit: 100,
    offset: 0,
    scenes: [],
  });
  vi.mocked(api.fetchSiteSceneQualitySummary).mockResolvedValue(null);
  vi.mocked(api.fetchSiteSources).mockResolvedValue({ monitoring_site_id: "site-1", sources: [] });
  vi.mocked(api.fetchSiteSpectralComparisons).mockResolvedValue({
    monitoring_site_id: "site-1",
    runs: [],
  });
  vi.mocked(api.fetchSpectralComparisonArtifacts).mockResolvedValue({
    comparison_run_id: "run-1",
    artifacts: [],
  });
}

describe("SiteDetailsDrawer", () => {
  it("shows the site name and closes when the close button is clicked", async () => {
    mockEmptyResponses();
    const onClose = vi.fn();
    const user = userEvent.setup();

    render(<SiteDetailsDrawer site={makeArtsvanik()} onClose={onClose} />);

    expect(screen.getByRole("heading", { name: "Artsvanik Tailings Storage Facility" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Close details" }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("closes when Escape is pressed", async () => {
    mockEmptyResponses();
    const onClose = vi.fn();
    const user = userEvent.setup();

    render(<SiteDetailsDrawer site={makeArtsvanik()} onClose={onClose} />);
    await user.keyboard("{Escape}");

    expect(onClose).toHaveBeenCalledOnce();
  });

  it("shows the exact concise exploratory-analysis disclaimer, always visible", async () => {
    mockEmptyResponses();
    render(<SiteDetailsDrawer site={makeArtsvanik()} onClose={vi.fn()} />);

    expect(
      screen.getByText("Exploratory analysis — not an environmental or safety conclusion.")
    ).toBeInTheDocument();
  });

  it("exposes four accessible tabs, defaulting to Overview", async () => {
    mockEmptyResponses();
    render(<SiteDetailsDrawer site={makeArtsvanik()} onClose={vi.fn()} />);

    const tablist = screen.getByRole("tablist", { name: "Site detail sections" });
    const tabs = within(tablist).getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual([
      "Overview",
      "Satellite comparison",
      "Evidence",
      "Technical details",
    ]);
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Evidence" })).toHaveAttribute("aria-selected", "false");
  });

  it("switches tabpanel visibility when a tab is clicked", async () => {
    mockEmptyResponses();
    const user = userEvent.setup();
    render(<SiteDetailsDrawer site={makeArtsvanik()} onClose={vi.fn()} />);

    const overviewPanel = document.getElementById("drawer-panel-overview");
    const evidencePanel = document.getElementById("drawer-panel-evidence");

    expect(overviewPanel).not.toHaveAttribute("hidden");
    expect(evidencePanel).toHaveAttribute("hidden");

    await user.click(screen.getByRole("tab", { name: "Evidence" }));

    expect(evidencePanel).not.toHaveAttribute("hidden");
    expect(overviewPanel).toHaveAttribute("hidden");
    expect(screen.getByRole("tab", { name: "Evidence" })).toHaveAttribute("aria-selected", "true");
  });

  it("supports ArrowRight/ArrowLeft/Home/End keyboard navigation between tabs", async () => {
    mockEmptyResponses();
    const user = userEvent.setup();
    render(<SiteDetailsDrawer site={makeArtsvanik()} onClose={vi.fn()} />);

    const overviewTab = screen.getByRole("tab", { name: "Overview" });
    overviewTab.focus();

    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Satellite comparison" })).toHaveFocus();
    expect(screen.getByRole("tab", { name: "Satellite comparison" })).toHaveAttribute(
      "aria-selected",
      "true"
    );

    await user.keyboard("{ArrowLeft}");
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveFocus();

    await user.keyboard("{End}");
    expect(screen.getByRole("tab", { name: "Technical details" })).toHaveFocus();

    await user.keyboard("{Home}");
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveFocus();
  });

  it("resets to the Overview tab when a different site is selected", async () => {
    mockEmptyResponses();
    const user = userEvent.setup();
    const { rerender } = render(<SiteDetailsDrawer site={makeArtsvanik()} onClose={vi.fn()} />);

    await user.click(screen.getByRole("tab", { name: "Evidence" }));
    expect(screen.getByRole("tab", { name: "Evidence" })).toHaveAttribute("aria-selected", "true");

    const otherSite: MonitoringSiteFeature = {
      ...makeArtsvanik(),
      id: "site-2",
      properties: { ...makeArtsvanik().properties, name: "Another Site" },
    };
    rerender(<SiteDetailsDrawer site={otherSite} onClose={vi.fn()} />);

    await waitFor(() =>
      expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true")
    );
  });
});
