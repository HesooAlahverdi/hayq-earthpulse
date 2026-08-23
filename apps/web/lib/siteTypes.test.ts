import { describe, expect, it } from "vitest";

import { resolveSiteColor, SITE_TYPE_META, SITE_TYPE_ORDER } from "./siteTypes";

describe("siteTypes", () => {
  it("gives every site type in SITE_TYPE_ORDER a distinct marker color", () => {
    const colors = SITE_TYPE_ORDER.map((siteType) => SITE_TYPE_META[siteType].color);
    expect(new Set(colors).size).toBe(colors.length);
  });

  it("resolves the configured color for a known site type", () => {
    expect(resolveSiteColor("mine")).toBe(SITE_TYPE_META.mine.color);
  });

  it("falls back to the 'other' color for an unrecognized site type", () => {
    // @ts-expect-error -- deliberately passing a value outside the SiteType union
    expect(resolveSiteColor("not_a_real_type")).toBe(SITE_TYPE_META.other.color);
  });
});
