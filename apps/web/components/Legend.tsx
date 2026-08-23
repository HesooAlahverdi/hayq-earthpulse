import { SITE_TYPE_META, SITE_TYPE_ORDER } from "@/lib/siteTypes";

export default function Legend() {
  return (
    <section className="map-legend" aria-label="Marker color legend">
      <h2>Legend</h2>
      <ul>
        {SITE_TYPE_ORDER.map((siteType) => {
          const meta = SITE_TYPE_META[siteType];
          return (
            <li key={siteType}>
              <span
                className="legend-swatch"
                style={{ backgroundColor: meta.color }}
                aria-hidden="true"
              />
              {meta.label}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
