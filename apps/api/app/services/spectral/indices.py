"""Standard normalized-difference spectral indices.

Every index is a plain normalized difference of two reflectance bands,
mathematically bounded to [-1, 1] whenever both inputs are non-negative and
the denominator is non-zero. This module computes the formulas only -- it
never labels a value or a before/after difference as contamination,
leakage, vegetation damage, water expansion, tailings movement, anomaly, or
risk. See docs/spectral-comparison.md.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

INDEX_FORMULAS: dict[str, str] = {
    "NDVI": "(B08 - B04) / (B08 + B04)",
    "NDWI": "(B03 - B08) / (B03 + B08)",
    "MNDWI": "(B03 - B11) / (B03 + B11)",
    "NDMI": "(B08 - B11) / (B08 + B11)",
    "NBR": "(B08 - B12) / (B08 + B12)",
}


def safe_normalized_difference(
    a: np.ndarray, b: np.ndarray, valid: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Returns `(index, index_valid)`: `(a - b) / (a + b)`, `nan` wherever
    `valid` is False or the denominator is exactly zero (never a divide
    warning, never a silently wrong `inf`/`nan` propagating as if it were a
    real value).
    """
    denominator = a + b
    nonzero = denominator != 0
    result = np.full(a.shape, np.nan, dtype=np.float64)
    combined_valid = valid & nonzero
    np.divide(a - b, denominator, out=result, where=combined_valid)
    result = np.where(combined_valid, result, np.nan)
    return result, combined_valid


@dataclass(frozen=True)
class RangeValidation:
    out_of_range_count: int
    checked_count: int
    max_abs_value: float | None

    @property
    def all_in_range(self) -> bool:
        return self.out_of_range_count == 0


def validate_index_range(
    index: np.ndarray, valid: np.ndarray, *, tolerance: float = 1e-6
) -> RangeValidation:
    """Confirms every valid index pixel falls within [-1, 1] (within a
    small floating-point tolerance) -- a formula/masking bug check, not a
    data "fix": out-of-range pixels are counted and reported, never
    silently clipped.
    """
    values = index[valid]
    if values.size == 0:
        return RangeValidation(out_of_range_count=0, checked_count=0, max_abs_value=None)
    out_of_range = np.abs(values) > (1.0 + tolerance)
    return RangeValidation(
        out_of_range_count=int(np.count_nonzero(out_of_range)),
        checked_count=int(values.size),
        max_abs_value=float(np.max(np.abs(values))),
    )


def compute_indices(
    bands: dict[str, np.ndarray], valid: np.ndarray
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """`bands` must contain B03, B04, B08, B11, B12 reflectance grids (same
    shape as `valid`). Returns `{index_name: (values, index_valid)}` for
    every formula in `INDEX_FORMULAS`.
    """
    required = {"B03", "B04", "B08", "B11", "B12"}
    missing = required - bands.keys()
    if missing:
        raise ValueError(f"missing required bands for index computation: {sorted(missing)}")

    ndvi = safe_normalized_difference(bands["B08"], bands["B04"], valid)
    ndwi = safe_normalized_difference(bands["B03"], bands["B08"], valid)
    mndwi = safe_normalized_difference(bands["B03"], bands["B11"], valid)
    ndmi = safe_normalized_difference(bands["B08"], bands["B11"], valid)
    nbr = safe_normalized_difference(bands["B08"], bands["B12"], valid)

    return {
        "NDVI": ndvi,
        "NDWI": ndwi,
        "MNDWI": mndwi,
        "NDMI": ndmi,
        "NBR": nbr,
    }
