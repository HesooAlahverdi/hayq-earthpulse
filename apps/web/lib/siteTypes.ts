import type { SiteType } from "./types";

export const SITE_TYPE_ORDER: SiteType[] = [
  "tailings_facility",
  "mine",
  "river_segment",
  "lake",
  "landfill",
  "forest_zone",
  "other",
];

type SiteTypeMeta = {
  label: string;
  color: string;
};

export const SITE_TYPE_META: Record<SiteType, SiteTypeMeta> = {
  tailings_facility: { label: "Tailings facility", color: "#e2445c" },
  mine: { label: "Mine", color: "#f2994a" },
  river_segment: { label: "River segment", color: "#2f80ed" },
  lake: { label: "Lake", color: "#56ccf2" },
  landfill: { label: "Landfill", color: "#9b51e0" },
  forest_zone: { label: "Forest zone", color: "#27ae60" },
  other: { label: "Other", color: "#8a94a6" },
};

export function resolveSiteColor(siteType: SiteType): string {
  return SITE_TYPE_META[siteType]?.color ?? SITE_TYPE_META.other.color;
}

export function resolveSiteLabel(siteType: SiteType): string {
  return SITE_TYPE_META[siteType]?.label ?? siteType;
}
