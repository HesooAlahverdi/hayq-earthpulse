"""Conservative technical screening rule for optical-analysis suitability.

This is deliberately **not** an environmental, change-detection, or safety
conclusion -- it only screens out scenes whose SCL-derived AOI statistics
or provider match are too poor to analyze at all. Per Milestone 5B-1,
this rule is implemented and tested but never applied during a dry run,
and no code path in this milestone writes its result to
`site_scene_links.suitable_for_analysis` (that stays `null` until a future
milestone actually acts on it) -- see docs/scene-quality-assessment.md.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SuitabilityThresholds:
    max_combined_obstructed_fraction: float = 0.10
    max_no_data_fraction: float = 0.05
    min_valid_pixel_fraction: float = 0.50


DEFAULT_THRESHOLDS = SuitabilityThresholds()


def is_candidate_suitable(
    *,
    unambiguous_match: bool,
    crs_valid: bool,
    valid_pixel_fraction: float,
    combined_obstructed_fraction: float,
    no_data_fraction: float,
    thresholds: SuitabilityThresholds = DEFAULT_THRESHOLDS,
) -> bool:
    return (
        unambiguous_match
        and crs_valid
        and valid_pixel_fraction >= thresholds.min_valid_pixel_fraction
        and combined_obstructed_fraction <= thresholds.max_combined_obstructed_fraction
        and no_data_fraction <= thresholds.max_no_data_fraction
    )
