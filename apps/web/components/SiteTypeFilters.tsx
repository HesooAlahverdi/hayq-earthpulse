import { SITE_TYPE_META, SITE_TYPE_ORDER } from "@/lib/siteTypes";
import type { SiteType } from "@/lib/types";

type SiteTypeFiltersProps = {
  selectedTypes: ReadonlySet<SiteType>;
  onToggle: (siteType: SiteType) => void;
};

export default function SiteTypeFilters({ selectedTypes, onToggle }: SiteTypeFiltersProps) {
  return (
    <section className="site-filters" aria-label="Filter by site type">
      <h2>Site type</h2>
      <ul>
        {SITE_TYPE_ORDER.map((siteType) => {
          const meta = SITE_TYPE_META[siteType];
          return (
            <li key={siteType}>
              <label>
                <input
                  type="checkbox"
                  checked={selectedTypes.has(siteType)}
                  onChange={() => onToggle(siteType)}
                />
                <span
                  className="legend-swatch"
                  style={{ backgroundColor: meta.color }}
                  aria-hidden="true"
                />
                {meta.label}
              </label>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
