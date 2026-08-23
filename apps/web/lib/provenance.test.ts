import { describe, expect, it } from "vitest";

import {
  formatDataQualityBadge,
  formatProvenanceSummary,
  formatPublicationDate,
  formatSourceCount,
  formatSourceType,
  formatVerificationDate,
  formatVerificationStatus,
} from "./provenance";

describe("formatSourceCount", () => {
  it("uses singular phrasing for exactly one source", () => {
    expect(formatSourceCount(1)).toBe("1 supporting source");
  });

  it("uses plural phrasing for zero or many sources", () => {
    expect(formatSourceCount(0)).toBe("0 supporting sources");
    expect(formatSourceCount(3)).toBe("3 supporting sources");
  });
});

describe("formatVerificationDate", () => {
  it("reports 'Not yet verified' when there is no verification date", () => {
    expect(formatVerificationDate(null)).toBe("Not yet verified");
  });

  it("reports 'Not yet verified' for an unparsable date string", () => {
    expect(formatVerificationDate("not-a-date")).toBe("Not yet verified");
  });

  it("formats a valid ISO date string", () => {
    expect(formatVerificationDate("2026-03-05T00:00:00Z")).toMatch(/Verified/);
    expect(formatVerificationDate("2026-03-05T00:00:00Z")).toMatch(/2026/);
  });
});

describe("formatProvenanceSummary", () => {
  it("combines source count and verification status", () => {
    const summary = formatProvenanceSummary({
      supporting_source_count: 2,
      last_verified_at: null,
    });
    expect(summary).toBe("2 supporting sources · Not yet verified");
  });
});

describe("formatSourceType (Milestone 5D)", () => {
  it("formats known source_type values into readable labels", () => {
    expect(formatSourceType("international_organization")).toBe("International organization");
    expect(formatSourceType("company_disclosure")).toBe("Company disclosure");
    expect(formatSourceType("unverified_community_report")).toBe("Unverified community report");
  });

  it("falls back to the raw value for an unrecognized type", () => {
    expect(formatSourceType("something_new")).toBe("something_new");
  });
});

describe("formatPublicationDate (Milestone 5D)", () => {
  it("reports when no publication date is recorded", () => {
    expect(formatPublicationDate(null)).toBe("Publication date not recorded");
  });

  it("formats a valid publication date", () => {
    const text = formatPublicationDate("2016-04-01");
    expect(text).toMatch(/2016/);
  });
});

describe("formatVerificationStatus (Milestone 5D)", () => {
  it("reports 'Not yet verified' when there is no verification date", () => {
    expect(formatVerificationStatus(null)).toBe("Not yet verified");
  });

  it("reports 'Verified' when a verification date is present", () => {
    expect(formatVerificationStatus("2026-03-05T00:00:00Z")).toBe("Verified");
  });
});

describe("formatDataQualityBadge (Milestone 5D)", () => {
  it("labels each data_quality value distinctly", () => {
    expect(formatDataQualityBadge("provisional")).toBe("Provisional data");
    expect(formatDataQualityBadge("verified")).toBe("Verified data");
    expect(formatDataQualityBadge("synthetic")).toBe("Synthetic data");
  });
});
