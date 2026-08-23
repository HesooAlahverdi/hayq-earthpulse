"use client";

import { useEffect, useState } from "react";

import {
  fetchSiteSpectralComparisons,
  fetchSpectralComparisonArtifacts,
  spectralArtifactContentUrl,
} from "@/lib/api";
import { formatAcquisitionDate } from "@/lib/satellite";
import {
  AOI_NOT_BOUNDARY_WORDING,
  INDEX_LIMITATION_WORDING,
  NO_CONCLUSION_WORDING,
  OBSERVED_DIFFERENCE_WORDING,
  SPECTRAL_VIEW_OPTIONS,
  afterArtifactType,
  beforeArtifactType,
  differenceArtifactType,
  findArtifactByType,
  formatEffectSize,
  formatMedian,
  formatMedianDifference,
  formatViewExplanation,
  formatViewLabel,
  type SpectralViewOption,
} from "@/lib/spectralComparison";
import type {
  SpectralComparisonArtifactRead,
  SpectralComparisonRunRead,
  SpectralIndexName,
} from "@/lib/types";

type Props = {
  siteId: string;
};

type ImageStatus = "loading" | "loaded" | "error";

function isIndexView(view: SpectralViewOption): view is SpectralIndexName {
  return view !== "rgb" && view !== "false_color";
}

function ComparisonImage({
  src,
  alt,
  className,
}: {
  src: string;
  alt: string;
  className?: string;
}) {
  const [status, setStatus] = useState<ImageStatus>("loading");

  useEffect(() => {
    setStatus("loading");
  }, [src]);

  return (
    <span className="comparison-image-wrapper">
      {status !== "error" && (
        <img
          src={src}
          alt={alt}
          className={className}
          onLoad={() => setStatus("loaded")}
          onError={() => setStatus("error")}
        />
      )}
      {status === "loading" && (
        <span className="image-spinner-overlay" role="status">
          <span className="image-spinner" aria-hidden="true" />
          <span className="visually-hidden">Loading imagery…</span>
        </span>
      )}
      {status === "error" && (
        <span className="image-error-message" role="alert">
          Image failed to load.
        </span>
      )}
    </span>
  );
}

// Improved presentation only (Milestone 5D) -- reuses the same fetched
// run/artifacts and the exact same descriptive-statistics values as
// Milestone 5C-2; nothing here recomputes or alters a statistic, formula,
// or persisted record. See docs/spectral-comparison.md.
export default function SatelliteComparisonTab({ siteId }: Props) {
  const [loaded, setLoaded] = useState(false);
  const [run, setRun] = useState<SpectralComparisonRunRead | null>(null);
  const [artifacts, setArtifacts] = useState<SpectralComparisonArtifactRead[]>([]);
  const [view, setView] = useState<SpectralViewOption>("rgb");
  const [sliderPosition, setSliderPosition] = useState(50);
  const [showDifference, setShowDifference] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoaded(false);
    setRun(null);
    setArtifacts([]);
    setView("rgb");
    setSliderPosition(50);
    setShowDifference(false);

    fetchSiteSpectralComparisons(siteId).then((result) => {
      if (cancelled) return;
      const completed = result?.runs.find((r) => r.status === "completed") ?? null;
      setRun(completed);
      if (!completed) {
        setLoaded(true);
        return;
      }
      fetchSpectralComparisonArtifacts(completed.id).then((artifactResult) => {
        if (cancelled) return;
        setArtifacts(artifactResult?.artifacts ?? []);
        setLoaded(true);
      });
    });

    return () => {
      cancelled = true;
    };
  }, [siteId]);

  const handleViewChange = (nextView: SpectralViewOption) => {
    setView(nextView);
    setShowDifference(false);
  };

  return (
    <div className="satellite-comparison-tab">
      {!loaded ? (
        <p className="hint">Loading exploratory spectral comparison…</p>
      ) : !run ? (
        <p className="empty-state">No reviewed spectral comparison published yet for this site.</p>
      ) : (
        <ComparisonBody
          run={run}
          artifacts={artifacts}
          view={view}
          onViewChange={handleViewChange}
          sliderPosition={sliderPosition}
          onSliderChange={setSliderPosition}
          showDifference={showDifference}
          onShowDifferenceChange={setShowDifference}
        />
      )}
    </div>
  );
}

function ComparisonBody({
  run,
  artifacts,
  view,
  onViewChange,
  sliderPosition,
  onSliderChange,
  showDifference,
  onShowDifferenceChange,
}: {
  run: SpectralComparisonRunRead;
  artifacts: SpectralComparisonArtifactRead[];
  view: SpectralViewOption;
  onViewChange: (view: SpectralViewOption) => void;
  sliderPosition: number;
  onSliderChange: (value: number) => void;
  showDifference: boolean;
  onShowDifferenceChange: (value: boolean) => void;
}) {
  const beforeArtifact = findArtifactByType(artifacts, beforeArtifactType(view));
  const afterArtifact = findArtifactByType(artifacts, afterArtifactType(view));
  const diffArtifact = findArtifactByType(artifacts, differenceArtifactType(view));
  const indexResult = isIndexView(view) ? run.result_summary.indices[view] : undefined;

  const beforeDate = formatAcquisitionDate(run.result_summary.before_acquisition_datetime);
  const afterDate = formatAcquisitionDate(run.result_summary.after_acquisition_datetime);
  const viewLabel = formatViewLabel(view);

  return (
    <div className="comparison-body">
      <div className="comparison-date-labels">
        <span className="comparison-date-label comparison-date-before">BEFORE — {beforeDate}</span>
        <span className="comparison-date-label comparison-date-after">AFTER — {afterDate}</span>
      </div>

      <label className="spectral-view-selector">
        View:
        <select
          aria-label="Comparison view"
          value={view}
          onChange={(event) => onViewChange(event.target.value as SpectralViewOption)}
        >
          {SPECTRAL_VIEW_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {formatViewLabel(option)}
            </option>
          ))}
        </select>
      </label>
      <p className="view-explanation">{formatViewExplanation(view)}</p>

      <div className="compare-mode-toggle" role="group" aria-label="Comparison display mode">
        <button
          type="button"
          aria-pressed={sliderPosition === 0}
          onClick={() => onSliderChange(0)}
        >
          Before
        </button>
        <button
          type="button"
          aria-pressed={sliderPosition === 100}
          onClick={() => onSliderChange(100)}
        >
          After
        </button>
        <button
          type="button"
          aria-pressed={showDifference}
          disabled={!diffArtifact}
          onClick={() => onShowDifferenceChange(!showDifference)}
        >
          Difference
        </button>
      </div>

      {beforeArtifact && afterArtifact ? (
        <div className="spectral-slider" data-testid="spectral-slider">
          <ComparisonImage
            src={spectralArtifactContentUrl(afterArtifact.id)}
            alt={`After — ${afterDate} (${viewLabel})`}
            className="spectral-slider-after"
          />
          <div
            className="spectral-slider-before-clip"
            style={{ clipPath: `inset(0 ${100 - sliderPosition}% 0 0)` }}
          >
            <ComparisonImage
              src={spectralArtifactContentUrl(beforeArtifact.id)}
              alt={`Before — ${beforeDate} (${viewLabel})`}
              className="spectral-slider-before"
            />
          </div>
          <input
            type="range"
            min={0}
            max={100}
            value={sliderPosition}
            aria-label="Before/after comparison slider"
            onChange={(event) => onSliderChange(Number(event.target.value))}
            className="spectral-slider-input"
          />
        </div>
      ) : (
        <p className="hint">Preview imagery not available for this view.</p>
      )}

      {showDifference && diffArtifact && (
        <figure className="spectral-difference">
          <ComparisonImage
            src={spectralArtifactContentUrl(diffArtifact.id)}
            alt={`${viewLabel} difference, after minus before`}
          />
          <figcaption>{viewLabel} difference (after − before)</figcaption>
        </figure>
      )}

      {indexResult && (
        <details className="technical-statistics-disclosure">
          <summary>View technical statistics</summary>
          <table className="spectral-stats-table">
            <caption>{viewLabel} descriptive statistics</caption>
            <tbody>
              <tr>
                <th scope="row">Median (before)</th>
                <td>{formatMedian(indexResult.before.median)}</td>
              </tr>
              <tr>
                <th scope="row">Median (after)</th>
                <td>{formatMedian(indexResult.after.median)}</td>
              </tr>
              <tr>
                <th scope="row">Median difference</th>
                <td>{formatMedianDifference(indexResult.median_difference)}</td>
              </tr>
              <tr>
                <th scope="row">Robust effect size</th>
                <td>{formatEffectSize(indexResult.robust_effect_size)}</td>
              </tr>
              <tr>
                <th scope="row">Valid pixels (before / after)</th>
                <td>
                  {indexResult.before.valid_pixel_count.toLocaleString()} /{" "}
                  {indexResult.after.valid_pixel_count.toLocaleString()}
                </td>
              </tr>
            </tbody>
          </table>
        </details>
      )}

      <div className="spectral-disclaimers">
        <p>{OBSERVED_DIFFERENCE_WORDING}</p>
        <p>{AOI_NOT_BOUNDARY_WORDING}</p>
        <p>{NO_CONCLUSION_WORDING}</p>
        <p>{INDEX_LIMITATION_WORDING}</p>
      </div>
    </div>
  );
}
