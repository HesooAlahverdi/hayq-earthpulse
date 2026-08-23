"""Builds the analysis exclusion mask from a resampled Scene Classification
Layer (SCL) grid.

Excludes exactly the SCL classes documented in
docs/scene-quality-assessment.md's obstruction fractions, plus no-data and
saturated/defective pixels: 0 (no data), 1 (saturated/defective), 3 (cloud
shadow), 8 (medium-probability cloud), 9 (high-probability cloud), 10 (thin
cirrus), 11 (snow/ice). Everything else (2 dark area, 4 vegetation, 5 bare
soil, 6 water, 7 cloud low-probability/unclassified) is kept.
"""

from __future__ import annotations

import numpy as np

SCL_NO_DATA = 0
SCL_SATURATED_DEFECTIVE = 1
SCL_CLOUD_SHADOW = 3
SCL_CLOUD_MEDIUM_PROBABILITY = 8
SCL_CLOUD_HIGH_PROBABILITY = 9
SCL_THIN_CIRRUS = 10
SCL_SNOW_ICE = 11

MASK_DEFINITION: dict[str, list[int]] = {
    "no_data": [SCL_NO_DATA],
    "saturated_defective": [SCL_SATURATED_DEFECTIVE],
    "cloud_shadow": [SCL_CLOUD_SHADOW],
    "medium_cloud": [SCL_CLOUD_MEDIUM_PROBABILITY],
    "high_cloud": [SCL_CLOUD_HIGH_PROBABILITY],
    "cirrus": [SCL_THIN_CIRRUS],
    "snow_ice": [SCL_SNOW_ICE],
}

_EXCLUDED_CLASSES = frozenset(
    value for values in MASK_DEFINITION.values() for value in values
)


def build_scl_exclusion_mask(scl_grid: np.ndarray, scl_valid: np.ndarray) -> np.ndarray:
    """Returns a boolean array (True = usable pixel) the same shape as
    `scl_grid`: excludes every SCL class in `MASK_DEFINITION`, and any
    pixel the grid resampling itself marked invalid (`scl_valid=False`,
    e.g. it fell outside the source raster's window).
    """
    if scl_grid.shape != scl_valid.shape:
        raise ValueError("scl_grid and scl_valid must have the same shape")

    rounded = np.rint(scl_grid).astype(np.int64)
    excluded = np.isin(rounded, list(_EXCLUDED_CLASSES))
    return scl_valid & ~excluded
