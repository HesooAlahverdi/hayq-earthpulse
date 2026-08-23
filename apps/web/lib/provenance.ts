import type { MonitoringSiteProperties } from "./types";

export function formatVerificationDate(lastVerifiedAt: string | null): string {
  if (!lastVerifiedAt) return "Not yet verified";
  const parsed = new Date(lastVerifiedAt);
  if (Number.isNaN(parsed.getTime())) return "Not yet verified";
  return `Verified ${parsed.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" })}`;
}

export function formatSourceCount(count: number): string {
  return count === 1 ? "1 supporting source" : `${count} supporting sources`;
}

export function formatProvenanceSummary(
  properties: Pick<MonitoringSiteProperties, "supporting_source_count" | "last_verified_at">
): string {
  return `${formatSourceCount(properties.supporting_source_count)} · ${formatVerificationDate(properties.last_verified_at)}`;
}

// --- Evidence tab formatting (Milestone 5D) -------------------------------

const SOURCE_TYPE_LABELS: Record<string, string> = {
  official_government: "Official government",
  international_organization: "International organization",
  peer_reviewed_research: "Peer-reviewed research",
  company_disclosure: "Company disclosure",
  ngo_open_data: "NGO / open data",
  unverified_community_report: "Unverified community report",
};

export function formatSourceType(sourceType: string): string {
  return SOURCE_TYPE_LABELS[sourceType] ?? sourceType;
}

export function formatPublicationDate(publicationDate: string | null): string {
  if (!publicationDate) return "Publication date not recorded";
  const parsed = new Date(publicationDate);
  if (Number.isNaN(parsed.getTime())) return publicationDate;
  return parsed.toLocaleDateString(undefined, { year: "numeric", month: "short" });
}

export function formatVerificationStatus(verifiedAt: string | null): string {
  return verifiedAt ? "Verified" : "Not yet verified";
}

const DATA_QUALITY_BADGE_LABELS: Record<MonitoringSiteProperties["data_quality"], string> = {
  verified: "Verified data",
  provisional: "Provisional data",
  synthetic: "Synthetic data",
};

export function formatDataQualityBadge(
  dataQuality: MonitoringSiteProperties["data_quality"]
): string {
  return DATA_QUALITY_BADGE_LABELS[dataQuality] ?? "Provisional data";
}
