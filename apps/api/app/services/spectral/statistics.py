"""Descriptive statistics only -- no significance testing, no environmental
interpretation. See docs/spectral-comparison.md.

`DIFFERENCE_LABEL` is the only phrase this module (and every caller) uses
to describe a before/after difference; it is never replaced with
"contamination", "leakage", "vegetation damage", "water expansion",
"tailings movement", "anomaly", or "risk".
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

DIFFERENCE_LABEL = "observed spectral differences within the exploratory search AOI"

# 1.4826 makes the median absolute deviation a consistent estimator of the
# standard deviation under normality -- the standard MAD->sigma scaling
# constant, used here only to build a robust (outlier-resistant) analogue
# of Cohen's d.
MAD_TO_SIGMA = 1.4826


@dataclass(frozen=True)
class DescriptiveStats:
    valid_pixel_count: int
    median: float | None
    mean: float | None
    std: float | None
    p5: float | None
    p25: float | None
    p75: float | None
    p95: float | None

    def to_dict(self) -> dict:
        return {
            "valid_pixel_count": self.valid_pixel_count,
            "median": self.median,
            "mean": self.mean,
            "std": self.std,
            "p5": self.p5,
            "p25": self.p25,
            "p75": self.p75,
            "p95": self.p95,
        }


def compute_descriptive_stats(values: np.ndarray) -> DescriptiveStats:
    """`values` must already be the flat array of *valid* pixels only (no
    nan/masked pixels included) -- callers filter before calling this.
    """
    finite = values[np.isfinite(values)]
    count = int(finite.size)
    if count == 0:
        return DescriptiveStats(
            valid_pixel_count=0,
            median=None,
            mean=None,
            std=None,
            p5=None,
            p25=None,
            p75=None,
            p95=None,
        )
    percentiles = np.percentile(finite, [5, 25, 75, 95])
    return DescriptiveStats(
        valid_pixel_count=count,
        median=float(np.median(finite)),
        mean=float(np.mean(finite)),
        std=float(np.std(finite)),
        p5=float(percentiles[0]),
        p25=float(percentiles[1]),
        p75=float(percentiles[2]),
        p95=float(percentiles[3]),
    )


def _median_absolute_deviation(values: np.ndarray, median: float) -> float:
    return float(np.median(np.abs(values - median)))


@dataclass(frozen=True)
class BeforeAfterComparison:
    before: DescriptiveStats
    after: DescriptiveStats
    median_difference: float | None
    robust_effect_size: float | None
    label: str = DIFFERENCE_LABEL

    def to_dict(self) -> dict:
        return {
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
            "median_difference": self.median_difference,
            "robust_effect_size": self.robust_effect_size,
            "label": self.label,
        }


def compare_before_after(
    before_values: np.ndarray, after_values: np.ndarray
) -> BeforeAfterComparison:
    """Computes descriptive stats for each date plus a robust, before/after
    comparison. `robust_effect_size` is a median-absolute-deviation analogue
    of Cohen's d: `(median_after - median_before) / pooled_robust_sigma`,
    where `pooled_robust_sigma` is the mean of each date's MAD scaled by
    `MAD_TO_SIGMA`. It is `None` whenever either date has fewer than 2 valid
    pixels or the pooled scale is zero (a degenerate, not-meaningful
    comparison) -- exploratory only, not a statistical significance test.
    """
    before_finite = before_values[np.isfinite(before_values)]
    after_finite = after_values[np.isfinite(after_values)]

    before_stats = compute_descriptive_stats(before_finite)
    after_stats = compute_descriptive_stats(after_finite)

    if before_stats.median is None or after_stats.median is None:
        return BeforeAfterComparison(
            before=before_stats, after=after_stats, median_difference=None, robust_effect_size=None
        )

    median_difference = after_stats.median - before_stats.median

    robust_effect_size: float | None = None
    if before_finite.size >= 2 and after_finite.size >= 2:
        mad_before = _median_absolute_deviation(before_finite, before_stats.median)
        mad_after = _median_absolute_deviation(after_finite, after_stats.median)
        pooled_sigma = MAD_TO_SIGMA * (mad_before + mad_after) / 2.0
        if pooled_sigma > 0:
            robust_effect_size = median_difference / pooled_sigma

    return BeforeAfterComparison(
        before=before_stats,
        after=after_stats,
        median_difference=median_difference,
        robust_effect_size=robust_effect_size,
    )
