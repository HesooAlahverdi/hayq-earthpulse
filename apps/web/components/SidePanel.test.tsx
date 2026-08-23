import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { MonitoringSiteFeature } from "@/lib/types";

import SidePanel from "./SidePanel";

function makeFeature(
  id: string,
  name: string,
  overrides: Partial<MonitoringSiteFeature["properties"]> = {}
): MonitoringSiteFeature {
  return {
    type: "Feature",
    id,
    geometry: { type: "Point", coordinates: [0, 0] },
    properties: {
      name,
      slug: name.toLowerCase().replace(/\s+/g, "-"),
      site_type: "lake",
      operational_status: "active",
      marz: "Test Marz",
      municipality: null,
      boundary: null,
      source_name: null,
      source_url: null,
      data_quality: "synthetic",
      supporting_source_count: 0,
      last_verified_at: null,
      is_demo: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
      ...overrides,
    },
  };
}

describe("SidePanel", () => {
  it("shows the required empty-state message when the database has zero sites", () => {
    render(
      <SidePanel
        loaded={true}
        totalCount={0}
        features={[]}
        selectedSiteId={null}
        onSelectSite={vi.fn()}
      />
    );

    expect(screen.getByText("No verified monitoring sites loaded yet.")).toBeInTheDocument();
  });

  it("shows a loading hint before the first fetch resolves", () => {
    render(
      <SidePanel
        loaded={false}
        totalCount={0}
        features={[]}
        selectedSiteId={null}
        onSelectSite={vi.fn()}
      />
    );

    expect(screen.getByText(/loading monitoring sites/i)).toBeInTheDocument();
    expect(screen.queryByText("No verified monitoring sites loaded yet.")).not.toBeInTheDocument();
  });

  it("distinguishes an empty filter result from an empty database", () => {
    render(
      <SidePanel
        loaded={true}
        totalCount={3}
        features={[]}
        selectedSiteId={null}
        onSelectSite={vi.fn()}
      />
    );

    expect(screen.getByText(/no sites match the selected filters/i)).toBeInTheDocument();
    expect(screen.queryByText("No verified monitoring sites loaded yet.")).not.toBeInTheDocument();
  });

  it("lists the visible sites and calls onSelectSite when one is clicked", async () => {
    const onSelectSite = vi.fn();
    const features = [makeFeature("a", "Site A"), makeFeature("b", "Site B")];

    render(
      <SidePanel
        loaded={true}
        totalCount={2}
        features={features}
        selectedSiteId={null}
        onSelectSite={onSelectSite}
      />
    );

    expect(screen.getByText("Site A")).toBeInTheDocument();
    expect(screen.getByText("Site B")).toBeInTheDocument();

    screen.getByText("Site A").closest("button")?.click();
    expect(onSelectSite).toHaveBeenCalledWith("a");
  });

  it("shows a Data Provenance summary for each listed site", () => {
    const features = [
      makeFeature("a", "Unverified Site", {
        supporting_source_count: 0,
        last_verified_at: null,
      }),
      makeFeature("b", "Verified Site", {
        supporting_source_count: 2,
        last_verified_at: "2026-02-01T00:00:00Z",
      }),
    ];

    render(
      <SidePanel
        loaded={true}
        totalCount={2}
        features={features}
        selectedSiteId={null}
        onSelectSite={vi.fn()}
      />
    );

    expect(screen.getByText(/0 supporting sources.*Not yet verified/)).toBeInTheDocument();
    expect(screen.getByText(/2 supporting sources.*Verified/)).toBeInTheDocument();
  });
});
