import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import type { MonitoringSiteFeature, MonitoringSiteSourceRead } from "@/lib/types";

import EvidenceTab from "./EvidenceTab";

vi.mock("@/lib/api", () => ({
  fetchSiteSources: vi.fn(),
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

function makeSource(overrides: Partial<MonitoringSiteSourceRead> = {}): MonitoringSiteSourceRead {
  return {
    data_source: {
      id: "source-1",
      name: "Armenia: Strategic Mineral Sector Sustainability Assessment",
      organization: "The World Bank",
      source_url: "https://www.eiti.am/file_manager/Useful%20materials/StrategicEng.pdf",
      license_name: null,
      license_url: null,
      retrieved_at: "2026-08-22T00:00:00Z",
      publication_date: "2016-04-01",
      source_type: "international_organization",
      geographic_scope: "Armenia (Syunik)",
      notes: null,
      checksum: "a".repeat(64),
      created_at: "2026-08-22T00:00:00Z",
      updated_at: "2026-08-22T00:00:00Z",
    },
    source_record_id: "pp. 114-119 (ARTSVANIK TSF profile)",
    evidence_url: "https://www.eiti.am/file_manager/Useful%20materials/StrategicEng.pdf",
    verification_notes: "Coordinate source.",
    verified_at: null,
    ...overrides,
  };
}

describe("EvidenceTab", () => {
  it("shows a loading hint before the fetch resolves", () => {
    vi.mocked(api.fetchSiteSources).mockReturnValue(new Promise(() => {}));

    render(<EvidenceTab siteId="site-1" site={makeArtsvanik()} />);

    expect(screen.getByText(/loading supporting evidence/i)).toBeInTheDocument();
  });

  it("makes it obvious that the site's location remains provisional", async () => {
    vi.mocked(api.fetchSiteSources).mockResolvedValue({ monitoring_site_id: "site-1", sources: [] });

    render(<EvidenceTab siteId="site-1" site={makeArtsvanik()} />);

    await waitFor(() => expect(screen.getByText(/provisional/i)).toBeInTheDocument());
  });

  it("renders a card per source with title, organization, publication date, type, citation, and link", async () => {
    const worldBank = makeSource();
    const zcmc = makeSource({
      data_source: {
        ...worldBank.data_source,
        id: "source-2",
        name: "Sustainability Report 2024",
        organization: "Zangezur Copper Molybdenum Combine CJSC",
        source_type: "company_disclosure",
        publication_date: "2024-01-01",
        source_url: "https://www.zcmc.am/upload/report.pdf",
      },
      source_record_id: "pp. 12-13, 120-121",
    });
    vi.mocked(api.fetchSiteSources).mockResolvedValue({
      monitoring_site_id: "site-1",
      sources: [worldBank, zcmc],
    });

    render(<EvidenceTab siteId="site-1" site={makeArtsvanik()} />);

    await waitFor(() =>
      expect(
        screen.getByText("Armenia: Strategic Mineral Sector Sustainability Assessment")
      ).toBeInTheDocument()
    );
    expect(screen.getByText("The World Bank")).toBeInTheDocument();
    expect(screen.getByText("International organization")).toBeInTheDocument();
    expect(screen.getByText("pp. 114-119 (ARTSVANIK TSF profile)")).toBeInTheDocument();

    expect(screen.getByText("Sustainability Report 2024")).toBeInTheDocument();
    expect(screen.getByText("Zangezur Copper Molybdenum Combine CJSC")).toBeInTheDocument();
    expect(screen.getByText("Company disclosure")).toBeInTheDocument();
    expect(screen.getByText("pp. 12-13, 120-121")).toBeInTheDocument();

    const links = screen.getAllByRole("link", { name: "View source document" });
    expect(links).toHaveLength(2);
    expect(links[0]).toHaveAttribute("target", "_blank");
    expect(links[0]).toHaveAttribute("rel", expect.stringContaining("noopener"));
  });

  it("shows 'Not yet verified' for a source with no verified_at", async () => {
    vi.mocked(api.fetchSiteSources).mockResolvedValue({
      monitoring_site_id: "site-1",
      sources: [makeSource({ verified_at: null })],
    });

    render(<EvidenceTab siteId="site-1" site={makeArtsvanik()} />);

    await waitFor(() => expect(screen.getByText("Not yet verified")).toBeInTheDocument());
  });

  it("shows an empty state when the site has no recorded sources", async () => {
    vi.mocked(api.fetchSiteSources).mockResolvedValue({ monitoring_site_id: "site-1", sources: [] });

    render(<EvidenceTab siteId="site-1" site={makeArtsvanik()} />);

    await waitFor(() =>
      expect(screen.getByText("No supporting sources recorded for this site.")).toBeInTheDocument()
    );
  });
});
