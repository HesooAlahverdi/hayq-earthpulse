"use client";

import { useEffect, useState } from "react";

import {
  fetchSiteScenes,
  fetchSiteSpectralComparisons,
} from "@/lib/api";
import {
  formatAlgorithm,
  formatAoiPixelCounts,
  formatBytesRead,
  formatResolutionAndCrs,
  formatValidPixelCount,
} from "@/lib/spectralComparison";
import type { SatelliteSceneRead, SpectralComparisonRunRead } from "@/lib/types";

import SatelliteObservations from "../SatelliteObservations";

type Props = {
  siteId: string;
};

type MaskDefinition = Record<string, number[]>;

type BandDefinition = {
  description?: string;
  resample_method?: string;
  native_resolution_m?: number;
};

type ReflectanceEntry = { scale?: number; offset?: number; source?: string };
type ReflectanceScaling = {
  before?: Record<string, ReflectanceEntry>;
  after?: Record<string, ReflectanceEntry>;
};

type GridParameters = {
  width?: number;
  height?: number;
  resolution_m?: number;
  extent?: { minx: number; miny: number; maxx: number; maxy: number };
};

function formatDateTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

// Dense, provenance-level technical content (Milestone 5D) -- relocated
// here from the satellite-comparison view so that tab stays readable for a
// non-technical audience. Every value below is read directly from the
// already-persisted `spectral_comparison_runs` row; nothing is
// recalculated. See docs/spectral-comparison.md.
export default function TechnicalDetailsTab({ siteId }: Props) {
  const [loaded, setLoaded] = useState(false);
  const [run, setRun] = useState<SpectralComparisonRunRead | null>(null);
  const [scenes, setScenes] = useState<SatelliteSceneRead[]>([]);

  useEffect(() => {
    let cancelled = false;
    setLoaded(false);
    setRun(null);
    setScenes([]);

    Promise.all([fetchSiteSpectralComparisons(siteId), fetchSiteScenes(siteId)]).then(
      ([runResult, sceneResult]) => {
        if (cancelled) return;
        const completed = runResult?.runs.find((r) => r.status === "completed") ?? null;
        setRun(completed);
        setScenes(sceneResult?.scenes ?? []);
        setLoaded(true);
      }
    );

    return () => {
      cancelled = true;
    };
  }, [siteId]);

  const beforeScene = run ? scenes.find((s) => s.id === run.before_scene_id) ?? null : null;
  const afterScene = run ? scenes.find((s) => s.id === run.after_scene_id) ?? null : null;

  const maskDefinition = (run?.mask_definition ?? {}) as MaskDefinition;
  const bandDefinitions = (run?.band_definitions ?? {}) as Record<string, BandDefinition>;
  const reflectanceScaling = (run?.processing_parameters?.reflectance_scaling ?? {}) as ReflectanceScaling;
  const grid = (run?.processing_parameters?.grid ?? {}) as GridParameters;
  const sourceCrs =
    typeof run?.processing_parameters?.source_crs === "string"
      ? (run.processing_parameters.source_crs as string)
      : null;
  const reflectanceBands = Array.from(
    new Set([...Object.keys(reflectanceScaling.before ?? {}), ...Object.keys(reflectanceScaling.after ?? {})])
  );

  return (
    <div className="technical-details-tab">
      {!loaded ? (
        <p className="hint">Loading technical details…</p>
      ) : !run ? (
        <p className="empty-state">No reviewed spectral comparison published yet for this site.</p>
      ) : (
        <>
          <h3>Source scenes</h3>
          <table className="technical-table">
            <thead>
              <tr>
                <th scope="col">Role</th>
                <th scope="col">Scene ID</th>
                <th scope="col">Acquisition time</th>
                <th scope="col">Relative orbit</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Before</th>
                <td className="mono">{beforeScene?.external_item_id ?? run.before_scene_id}</td>
                <td>{beforeScene ? formatDateTime(beforeScene.acquisition_datetime) : "—"}</td>
                <td>{beforeScene?.relative_orbit ?? "—"}</td>
              </tr>
              <tr>
                <th scope="row">After</th>
                <td className="mono">{afterScene?.external_item_id ?? run.after_scene_id}</td>
                <td>{afterScene ? formatDateTime(afterScene.acquisition_datetime) : "—"}</td>
                <td>{afterScene?.relative_orbit ?? "—"}</td>
              </tr>
            </tbody>
          </table>

          <h3>Analysis grid and pixel counts</h3>
          <ul className="technical-fact-list">
            <li>{formatResolutionAndCrs(run)}</li>
            {sourceCrs && <li>Source CRS: {sourceCrs}</li>}
            {grid.width && grid.height && (
              <li>
                Grid dimensions: {grid.width} × {grid.height} px
              </li>
            )}
            <li>{formatAoiPixelCounts(run)}</li>
            <li>{formatValidPixelCount(run)}</li>
            {run.processing_parameters?.aoi_pixel_inclusion_rule && (
              <li>
                AOI pixel inclusion rule: {String(run.processing_parameters.aoi_pixel_inclusion_rule)}
              </li>
            )}
            <li>{formatBytesRead(run.bytes_read)}</li>
            <li>Algorithm: {formatAlgorithm(run)}</li>
          </ul>

          <h3>Cloud / shadow / snow mask definition</h3>
          <table className="technical-table">
            <thead>
              <tr>
                <th scope="col">Category</th>
                <th scope="col">SCL class codes</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(maskDefinition).map(([category, codes]) => (
                <tr key={category}>
                  <th scope="row">{category.replace(/_/g, " ")}</th>
                  <td>{Array.isArray(codes) ? codes.join(", ") : String(codes)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3>Band definitions</h3>
          <table className="technical-table">
            <thead>
              <tr>
                <th scope="col">Band</th>
                <th scope="col">Description</th>
                <th scope="col">Native resolution</th>
                <th scope="col">Resample method</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(bandDefinitions).map(([band, def]) => (
                <tr key={band}>
                  <th scope="row">{band}</th>
                  <td>{def.description ?? "—"}</td>
                  <td>{def.native_resolution_m ? `${def.native_resolution_m} m` : "—"}</td>
                  <td>{def.resample_method ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3>Reflectance scaling</h3>
          <table className="technical-table">
            <thead>
              <tr>
                <th scope="col">Band</th>
                <th scope="col">Before (scale / offset)</th>
                <th scope="col">After (scale / offset)</th>
                <th scope="col">Source</th>
              </tr>
            </thead>
            <tbody>
              {reflectanceBands.map((band) => {
                const before = reflectanceScaling.before?.[band];
                const after = reflectanceScaling.after?.[band];
                return (
                  <tr key={band}>
                    <th scope="row">{band}</th>
                    <td>
                      {before ? `${before.scale ?? "—"} / ${before.offset ?? "—"}` : "—"}
                    </td>
                    <td>{after ? `${after.scale ?? "—"} / ${after.offset ?? "—"}` : "—"}</td>
                    <td>{before?.source ?? after?.source ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          <h3>Scientific limitations</h3>
          <ul className="technical-fact-list">
            {run.result_summary.scientific_limitations.map((limitation) => (
              <li key={limitation}>{limitation}</li>
            ))}
          </ul>
        </>
      )}

      <h3>Satellite scene catalog</h3>
      <SatelliteObservations siteId={siteId} />
    </div>
  );
}
