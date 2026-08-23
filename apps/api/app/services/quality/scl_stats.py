"""AOI-specific pixel statistics from a Sentinel-2 Scene Classification
Layer (SCL) window.

SCL class values (ESA Sen2Cor product definition): 0=no data,
1=saturated/defective, 2=dark area pixels, 3=cloud shadows,
4=vegetation, 5=bare soils, 6=water, 7=cloud low probability/unclassified,
8=cloud medium probability, 9=cloud high probability, 10=thin cirrus,
11=snow/ice.

SCL is **not a perfect ground-truth cloud mask** -- it is Sen2Cor's own
algorithmic classification, at 20 m resolution, produced as part of the
Sentinel-2 L2A processing baseline recorded on each assessment
(`algorithm_version`). It can misclassify bright surfaces as cloud/snow or
miss thin cloud; see docs/scene-quality-assessment.md for the full
limitations note. This module only counts and summarizes classes -- it
draws no environmental, change-detection, or risk conclusion.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SCL_NO_DATA = 0
SCL_CLOUD_SHADOW = 3
SCL_CLOUD_MEDIUM_PROBABILITY = 8
SCL_CLOUD_HIGH_PROBABILITY = 9
SCL_THIN_CIRRUS = 10
SCL_SNOW_ICE = 11

_ALL_CLASSES = range(12)
_OBSTRUCTED_CLASSES = (
    SCL_CLOUD_SHADOW,
    SCL_CLOUD_MEDIUM_PROBABILITY,
    SCL_CLOUD_HIGH_PROBABILITY,
    SCL_THIN_CIRRUS,
    SCL_SNOW_ICE,
)


@dataclass
class SclStats:
    total_pixels: int
    valid_pixels: int
    class_counts: dict[str, int]
    no_data_fraction: float
    cloud_shadow_fraction: float
    medium_cloud_fraction: float
    high_cloud_fraction: float
    cirrus_fraction: float
    snow_ice_fraction: float
    combined_obstructed_fraction: float
    clear_observation_fraction: float


def compute_scl_stats(scl_values: np.ndarray, aoi_mask: np.ndarray) -> SclStats:
    """`scl_values` and `aoi_mask` must be same-shape 2D arrays; `aoi_mask`
    is boolean, True where the pixel *center* falls inside the search AOI
    polygon (not just inside its rectangular bounding window).

    Fractions other than `no_data_fraction` are computed over
    `valid_pixels` (AOI pixels that aren't SCL class 0/no-data) -- a
    no-data pixel is neither "clear" nor "obstructed", so counting it in
    those denominators would understate both.
    """
    if scl_values.shape != aoi_mask.shape:
        raise ValueError("scl_values and aoi_mask must have the same shape")

    masked = scl_values[aoi_mask]
    total_pixels = int(masked.size)
    class_counts = {str(c): int(np.count_nonzero(masked == c)) for c in _ALL_CLASSES}

    no_data_count = class_counts[str(SCL_NO_DATA)]
    valid_pixels = total_pixels - no_data_count

    def frac(count: int) -> float:
        return (count / valid_pixels) if valid_pixels > 0 else 0.0

    cloud_shadow = frac(class_counts[str(SCL_CLOUD_SHADOW)])
    medium_cloud = frac(class_counts[str(SCL_CLOUD_MEDIUM_PROBABILITY)])
    high_cloud = frac(class_counts[str(SCL_CLOUD_HIGH_PROBABILITY)])
    cirrus = frac(class_counts[str(SCL_THIN_CIRRUS)])
    snow_ice = frac(class_counts[str(SCL_SNOW_ICE)])
    combined_obstructed = sum(frac(class_counts[str(c)]) for c in _OBSTRUCTED_CLASSES)
    clear_observation = (1.0 - combined_obstructed) if valid_pixels > 0 else 0.0

    return SclStats(
        total_pixels=total_pixels,
        valid_pixels=valid_pixels,
        class_counts=class_counts,
        no_data_fraction=(no_data_count / total_pixels) if total_pixels > 0 else 0.0,
        cloud_shadow_fraction=cloud_shadow,
        medium_cloud_fraction=medium_cloud,
        high_cloud_fraction=high_cloud,
        cirrus_fraction=cirrus,
        snow_ice_fraction=snow_ice,
        combined_obstructed_fraction=combined_obstructed,
        clear_observation_fraction=clear_observation,
    )
