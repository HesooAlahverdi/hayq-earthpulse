import type { MonitoringSiteFeature, SiteType } from "./types";

export function filterFeaturesByType(
  features: MonitoringSiteFeature[],
  selectedTypes: ReadonlySet<SiteType>
): MonitoringSiteFeature[] {
  if (selectedTypes.size === 0) return [];
  return features.filter((feature) => selectedTypes.has(feature.properties.site_type));
}
