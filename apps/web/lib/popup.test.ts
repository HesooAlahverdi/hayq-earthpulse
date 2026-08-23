import { describe, expect, it } from "vitest";

import { buildPopupContent } from "./popup";
import type { MonitoringSiteFeature, MonitoringSiteSourceRead } from "./types";

const baseFeature: MonitoringSiteFeature = {
  type: "Feature",
  id: "11111111-1111-1111-1111-111111111111",
  geometry: { type: "Point", coordinates: [0, 0] },
  properties: {
    name: "Synthetic Tailings Site",
    slug: "synthetic-tailings-site",
    site_type: "tailings_facility",
    operational_status: "active",
    marz: "Synthetic Marz",
    municipality: "Synthetic Municipality",
    boundary: null,
    source_name: "Synthetic Registry",
    source_url: "https://example.org/registry/1",
    data_quality: "synthetic",
    supporting_source_count: 2,
    last_verified_at: "2026-02-01T00:00:00Z",
    is_demo: true,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
};

describe("buildPopupContent", () => {
  it("renders name, human-readable type, status, marz, municipality, and data quality", () => {
    const content = buildPopupContent(baseFeature);
    const text = content.textContent ?? "";

    expect(content.querySelector("strong")?.textContent).toBe("Synthetic Tailings Site");
    expect(text).toContain("Type: Tailings facility");
    expect(text).toContain("Status: active");
    expect(text).toContain("Marz: Synthetic Marz");
    expect(text).toContain("Municipality: Synthetic Municipality");
    expect(text).toContain("Data quality: synthetic");
  });

  it("renders a source link when source_url is present", () => {
    const content = buildPopupContent(baseFeature);
    const link = content.querySelector("a");

    expect(link).not.toBeNull();
    expect(link?.getAttribute("href")).toBe("https://example.org/registry/1");
    expect(link?.textContent).toBe("Synthetic Registry");
    expect(link?.target).toBe("_blank");
    expect(link?.rel).toBe("noopener noreferrer");
  });

  it("renders a Data Provenance section with source count and verification date", () => {
    const content = buildPopupContent(baseFeature);
    const text = content.textContent ?? "";

    expect(text).toContain("Data Provenance");
    expect(text).toContain("2 supporting sources");
    expect(text).toContain("Verified");
  });

  it("shows 'Not yet verified' in the provenance section when there is no verification date", () => {
    const content = buildPopupContent({
      ...baseFeature,
      properties: { ...baseFeature.properties, last_verified_at: null, supporting_source_count: 0 },
    });

    expect(content.textContent).toContain("0 supporting sources");
    expect(content.textContent).toContain("Not yet verified");
  });

  it("falls back to 'Source' as link text when source_name is missing", () => {
    const content = buildPopupContent({
      ...baseFeature,
      properties: { ...baseFeature.properties, source_name: null },
    });

    expect(content.querySelector("a")?.textContent).toBe("Source");
  });

  it("omits the municipality row and the source link when they are absent", () => {
    const content = buildPopupContent({
      ...baseFeature,
      properties: {
        ...baseFeature.properties,
        municipality: null,
        source_url: null,
        source_name: null,
      },
    });

    expect(content.textContent).not.toContain("Municipality");
    expect(content.querySelector("a")).toBeNull();
  });

  it("renders each provenance source's organization, citation, and notes when provided", () => {
    const sources: MonitoringSiteSourceRead[] = [
      {
        data_source: {
          id: "s1",
          name: "Example Report",
          organization: "Example Organization",
          source_url: "https://example.org/report.pdf",
          license_name: null,
          license_url: null,
          retrieved_at: "2026-08-22T00:00:00Z",
          publication_date: "2020-01-01",
          source_type: "international_organization",
          geographic_scope: "Armenia (national)",
          notes: null,
          checksum: "deadbeef",
          created_at: "2026-08-22T00:00:00Z",
          updated_at: "2026-08-22T00:00:00Z",
        },
        source_record_id: "pp. 10-12",
        evidence_url: "https://example.org/report.pdf",
        verification_notes:
          "This point represents the dam toe only -- not the facility centroid or boundary.",
        verified_at: null,
      },
    ];

    const content = buildPopupContent(baseFeature, sources);
    const text = content.textContent ?? "";

    expect(text).toContain("Example Organization");
    expect(text).toContain("pp. 10-12");
    expect(text).toContain("dam toe only -- not the facility centroid or boundary");

    const link = content.querySelector(".site-popup-source a");
    expect(link?.getAttribute("href")).toBe("https://example.org/report.pdf");
  });

  it("renders no source-detail section when sources is null or empty", () => {
    const contentWithNull = buildPopupContent(baseFeature, null);
    const contentWithEmpty = buildPopupContent(baseFeature, []);

    expect(contentWithNull.querySelector(".site-popup-sources")).toBeNull();
    expect(contentWithEmpty.querySelector(".site-popup-sources")).toBeNull();
  });
});
