"use client";

import { useEffect, useState } from "react";

import { fetchSiteSceneQualitySummary, fetchSiteScenes } from "@/lib/api";
import {
  formatDataQualityBadge,
  formatSourceCount,
} from "@/lib/provenance";
import { formatAssessedCount, formatSuitableCount } from "@/lib/quality";
import { findLatestScene, formatAcquisitionDate, formatSceneCount } from "@/lib/satellite";
import type { MonitoringSiteFeature, SatelliteSceneRead, SceneQualitySummary } from "@/lib/types";

const ARTSVANIK_SLUG = "artsvanik-tailings-storage-facility";

const PROOF_OF_CONCEPT_MESSAGE =
  "Artsvanik is the first proof-of-concept site demonstrating the complete " +
  "monitoring workflow. The same architecture can be expanded nationally " +
  "when authoritative datasets become available.";

const EXPANSION_DOMAINS = [
  "Tailings facilities and mines",
  "Rivers and watersheds",
  "Lake Sevan and other lakes",
  "Landfills",
  "Forests and protected areas",
  "Air, water, and soil monitoring stations",
];

function capitalize(value: string): string {
  return value.length === 0 ? value : value.charAt(0).toUpperCase() + value.slice(1);
}

type OverviewTabProps = {
  siteId: string;
  site: MonitoringSiteFeature;
};

export default function OverviewTab({ siteId, site }: OverviewTabProps) {
  const [scenes, setScenes] = useState<SatelliteSceneRead[] | null>(null);
  const [qualitySummary, setQualitySummary] = useState<SceneQualitySummary | null>(null);

  useEffect(() => {
    let cancelled = false;
    setScenes(null);
    setQualitySummary(null);

    fetchSiteScenes(siteId).then((result) => {
      if (!cancelled) setScenes(result?.scenes ?? []);
    });
    fetchSiteSceneQualitySummary(siteId).then((result) => {
      if (!cancelled) setQualitySummary(result);
    });

    return () => {
      cancelled = true;
    };
  }, [siteId]);

  const { properties } = site;
  const isArtsvanik = properties.slug === ARTSVANIK_SLUG;
  const latest = scenes ? findLatestScene(scenes) : null;

  return (
    <div className="overview-tab">
      <div className="badge-row">
        <span className="badge badge-pilot">Pilot monitoring site</span>
        <span className="badge badge-quality">{formatDataQualityBadge(properties.data_quality)}</span>
      </div>

      <dl className="overview-facts">
        <div className="overview-fact">
          <dt>Location</dt>
          <dd>{properties.marz}, Armenia</dd>
        </div>
        {isArtsvanik && (
          <div className="overview-fact">
            <dt>Coordinate type</dt>
            <dd>Approximate dam-toe location, not a facility boundary</dd>
          </div>
        )}
        <div className="overview-fact">
          <dt>Operational status</dt>
          <dd>{capitalize(properties.operational_status)}</dd>
        </div>
        <div className="overview-fact">
          <dt>Evidence</dt>
          <dd>{formatSourceCount(properties.supporting_source_count)}</dd>
        </div>
      </dl>

      <h3>Satellite coverage</h3>
      {scenes === null || qualitySummary === null ? (
        <p className="hint">Loading satellite coverage…</p>
      ) : (
        <ul className="overview-satellite-summary">
          <li>{formatSceneCount(scenes.length)}</li>
          <li>
            {formatAssessedCount(qualitySummary.assessed_scene_count, qualitySummary.total_catalogued_scenes)}
          </li>
          <li>{formatSuitableCount(qualitySummary.technically_suitable_count)}</li>
          {latest && <li>Latest observation: {formatAcquisitionDate(latest.acquisition_datetime)}</li>}
        </ul>
      )}

      <p className="overview-poc-message">{PROOF_OF_CONCEPT_MESSAGE}</p>

      <section className="expansion-potential" aria-labelledby="expansion-potential-heading">
        <h3 id="expansion-potential-heading">National expansion potential</h3>
        <p className="hint">
          Future capabilities — not currently loaded national monitoring data.
        </p>
        <ul>
          {EXPANSION_DOMAINS.map((domain) => (
            <li key={domain}>{domain}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
