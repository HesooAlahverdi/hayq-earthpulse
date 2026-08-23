import { formatProvenanceSummary } from "@/lib/provenance";
import { SITE_TYPE_META } from "@/lib/siteTypes";
import type { MonitoringSiteFeature } from "@/lib/types";

type SidePanelProps = {
  loaded: boolean;
  totalCount: number;
  features: MonitoringSiteFeature[];
  selectedSiteId: string | null;
  onSelectSite: (siteId: string) => void;
};

export default function SidePanel({
  loaded,
  totalCount,
  features,
  selectedSiteId,
  onSelectSite,
}: SidePanelProps) {
  return (
    <section className="site-list" aria-label="Monitoring sites">
      <h2>Monitoring sites</h2>
      {!loaded ? (
        <p className="hint">Loading monitoring sites…</p>
      ) : totalCount === 0 ? (
        <p className="empty-state">No verified monitoring sites loaded yet.</p>
      ) : features.length === 0 ? (
        <p className="hint">No sites match the selected filters.</p>
      ) : (
        <ul>
          {features.map((feature) => {
            const meta = SITE_TYPE_META[feature.properties.site_type];
            const selected = feature.id === selectedSiteId;
            return (
              <li key={feature.id}>
                <button
                  type="button"
                  className={selected ? "site-item selected" : "site-item"}
                  onClick={() => onSelectSite(feature.id)}
                >
                  <span className="site-item-row">
                    <span
                      className="legend-swatch"
                      style={{ backgroundColor: meta?.color }}
                      aria-hidden="true"
                    />
                    <span className="site-name">{feature.properties.name}</span>
                    <span className="site-marz">{feature.properties.marz}</span>
                  </span>
                  <span className="site-provenance">
                    {formatProvenanceSummary(feature.properties)}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
