"use client";

import { useEffect, useState } from "react";

import { fetchSiteSceneQualitySummary, fetchSiteScenes } from "@/lib/api";
import {
  findAssessmentForScene,
  formatAlgorithm,
  formatAoiObstruction,
  formatAssessedCount,
  formatAssessmentDate,
  formatClearObservationPercentage,
  formatSuitableCount,
  TECHNICAL_SCREENING_DISCLAIMER,
} from "@/lib/quality";
import {
  findLatestScene,
  formatAcquisitionDate,
  formatAnalysisSuitability,
  formatCloudCover,
  formatCollectionAndPlatform,
  formatProviderAttribution,
  formatSceneCount,
} from "@/lib/satellite";
import type { SatelliteSceneRead, SceneQualitySummary } from "@/lib/types";

type SatelliteObservationsProps = {
  siteId: string | null;
};

// Metadata and quality-assessment statistics only, by design (Milestones
// 5A and 5B-1): shows how many scenes are catalogued, their acquisition/
// provider metadata, and (once assessed) AOI-level SCL cloud/shadow/snow
// obstruction -- never imagery, and never a claim that a scene shows an
// anomaly, pollution, deformation, or other environmental/risk event.
export default function SatelliteObservations({ siteId }: SatelliteObservationsProps) {
  const [scenes, setScenes] = useState<SatelliteSceneRead[] | null>(null);
  const [qualitySummary, setQualitySummary] = useState<SceneQualitySummary | null>(null);

  useEffect(() => {
    if (!siteId) {
      setScenes(null);
      setQualitySummary(null);
      return;
    }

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

  if (!siteId) return null;

  const latest = scenes ? findLatestScene(scenes) : null;
  const assessment = latest ? findAssessmentForScene(qualitySummary, latest.id) : null;

  return (
    <section className="satellite-observations" aria-label="Satellite observations">
      <h2>Satellite observations</h2>
      {scenes === null ? (
        <p className="hint">Loading satellite scene catalog…</p>
      ) : scenes.length === 0 ? (
        <p className="empty-state">No satellite scenes catalogued yet for this site.</p>
      ) : (
        <ul className="satellite-observations-summary">
          <li>{formatSceneCount(scenes.length)}</li>
          {latest && (
            <>
              <li>Latest acquisition: {formatAcquisitionDate(latest.acquisition_datetime)}</li>
              <li>{formatCollectionAndPlatform(latest)}</li>
              <li>{formatCloudCover(latest.cloud_cover)}</li>
              {assessment && assessment.combined_obstructed_fraction !== null && (
                <li>{formatAoiObstruction(assessment.combined_obstructed_fraction)}</li>
              )}
              <li>{formatProviderAttribution(latest.provider)}</li>
              <li>{formatAnalysisSuitability(latest.suitable_for_analysis)}</li>
            </>
          )}
          {qualitySummary && qualitySummary.assessed_scene_count > 0 && (
            <>
              <li>
                {formatAssessedCount(
                  qualitySummary.assessed_scene_count,
                  qualitySummary.total_catalogued_scenes
                )}
              </li>
              <li>{formatSuitableCount(qualitySummary.technically_suitable_count)}</li>
              {assessment && assessment.clear_observation_fraction !== null && (
                <li>{formatClearObservationPercentage(assessment.clear_observation_fraction)}</li>
              )}
              {assessment && (
                <li>{formatAssessmentDate(assessment.assessed_at)}</li>
              )}
              {assessment && (
                <li>{formatAlgorithm(assessment.algorithm_name, assessment.algorithm_version)}</li>
              )}
              <li className="hint">{TECHNICAL_SCREENING_DISCLAIMER}</li>
            </>
          )}
        </ul>
      )}
    </section>
  );
}
