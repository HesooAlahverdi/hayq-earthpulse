import type { SatelliteSceneRead } from "./types";

const PROVIDER_LABELS: Record<string, string> = {
  copernicus: "Copernicus Data Space Ecosystem",
  planetary_computer: "Microsoft Planetary Computer",
};

export function formatSceneCount(count: number): string {
  return count === 1 ? "1 catalogued scene" : `${count} catalogued scenes`;
}

export function findLatestScene(scenes: SatelliteSceneRead[]): SatelliteSceneRead | null {
  if (scenes.length === 0) return null;
  return scenes.reduce((latest, scene) =>
    new Date(scene.acquisition_datetime).getTime() > new Date(latest.acquisition_datetime).getTime()
      ? scene
      : latest
  );
}

export function formatAcquisitionDate(isoDatetime: string): string {
  const parsed = new Date(isoDatetime);
  if (Number.isNaN(parsed.getTime())) return "Unknown date";
  return parsed.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatCollectionAndPlatform(scene: Pick<SatelliteSceneRead, "collection" | "platform">): string {
  return scene.platform ? `${scene.collection} · ${scene.platform}` : scene.collection;
}

// Labeled "Provider scene cloud cover", not "cloud cover over the AOI" --
// this is the provider's own scene/tile-level figure, not a measurement of
// cloud cover specifically over the site's search AOI (see
// docs/satellite-catalog.md).
export function formatCloudCover(cloudCover: number | null): string {
  if (cloudCover === null) return "Provider scene cloud cover: not reported";
  return `Provider scene cloud cover: ${cloudCover.toFixed(1)}%`;
}

export function formatProviderAttribution(provider: string): string {
  return `Source: ${PROVIDER_LABELS[provider] ?? provider}`;
}

// Always "not assessed" in this milestone: no scene is ever auto-marked
// suitable for analysis (see docs/satellite-catalog.md and
// site_scene_links.suitable_for_analysis).
export function formatAnalysisSuitability(suitableForAnalysis: boolean | null): string {
  if (suitableForAnalysis === null) return "Analysis suitability not assessed";
  return suitableForAnalysis ? "Suitable for analysis" : "Not suitable for analysis";
}
