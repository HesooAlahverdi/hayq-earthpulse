import { formatProvenanceSummary } from "./provenance";
import { resolveSiteLabel } from "./siteTypes";
import type { MonitoringSiteFeature, MonitoringSiteSourceRead } from "./types";

// Builds real DOM nodes (rather than an HTML string) so untrusted site
// fields (name, marz, municipality, ...) never pass through innerHTML.
export function buildPopupContent(
  feature: MonitoringSiteFeature,
  sources: MonitoringSiteSourceRead[] | null = null
): HTMLElement {
  const { properties } = feature;

  const container = document.createElement("div");
  container.className = "site-popup";

  const title = document.createElement("strong");
  title.textContent = properties.name;
  container.appendChild(title);

  const rows: Array<[string, string | null]> = [
    ["Type", resolveSiteLabel(properties.site_type)],
    ["Status", properties.operational_status],
    ["Marz", properties.marz],
    ["Municipality", properties.municipality],
    ["Data quality", properties.data_quality],
  ];

  for (const [label, value] of rows) {
    if (!value) continue;
    const row = document.createElement("div");
    row.textContent = `${label}: ${value}`;
    container.appendChild(row);
  }

  if (properties.source_url) {
    const row = document.createElement("div");
    const link = document.createElement("a");
    link.href = properties.source_url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = properties.source_name || "Source";
    row.appendChild(link);
    container.appendChild(row);
  }

  const provenanceHeading = document.createElement("strong");
  provenanceHeading.className = "site-popup-provenance-heading";
  provenanceHeading.textContent = "Data Provenance";
  container.appendChild(provenanceHeading);

  const provenanceRow = document.createElement("div");
  provenanceRow.textContent = formatProvenanceSummary(properties);
  container.appendChild(provenanceRow);

  if (sources && sources.length > 0) {
    const list = document.createElement("div");
    list.className = "site-popup-sources";

    for (const source of sources) {
      const entry = document.createElement("div");
      entry.className = "site-popup-source";

      const sourceTitle = document.createElement("div");
      sourceTitle.className = "site-popup-source-title";
      sourceTitle.textContent = source.data_source.organization;
      entry.appendChild(sourceTitle);

      if (source.source_record_id) {
        const citation = document.createElement("div");
        citation.className = "site-popup-source-citation";
        citation.textContent = source.source_record_id;
        entry.appendChild(citation);
      }

      if (source.verification_notes) {
        const notes = document.createElement("div");
        notes.className = "site-popup-source-notes";
        notes.textContent = source.verification_notes;
        entry.appendChild(notes);
      }

      if (source.evidence_url) {
        const link = document.createElement("a");
        link.href = source.evidence_url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "View source document";
        entry.appendChild(link);
      }

      list.appendChild(entry);
    }

    container.appendChild(list);
  }

  return container;
}
