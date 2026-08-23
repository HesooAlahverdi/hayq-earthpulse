"""Resolves Sentinel-2 L2A digital-number -> surface-reflectance scaling
from product metadata, rather than hard-coding a constant.

Since ESA processing baseline 04.00 (introduced 2022-01-25), Sentinel-2 L2A
band digital numbers carry an additive offset (`BOA_ADD_OFFSET`, -1000) on
top of the long-standing x10000 quantification, i.e.
`reflectance = (DN - 1000) / 10000` for baseline >= 04.00, versus
`reflectance = DN / 10000` for older products. Blindly applying one
constant scale factor to every product would silently produce reflectance
values off by -0.1 for any baseline-04.00+ scene. This module always
prefers an explicit `raster:bands` scale/offset from the STAC asset itself
(when present) and falls back to the documented ESA baseline rule -- keyed
off `s2:processing_baseline`, itself read from product metadata, never
assumed -- only when no explicit metadata is present.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

# The long-standing Sentinel-2 L2A quantification value: reflectance =
# digital_number / QUANTIFICATION_VALUE (before any baseline offset).
QUANTIFICATION_VALUE = 10000.0
# BOA_ADD_OFFSET, applied to L2A digital numbers from processing baseline
# 04.00 onward (ESA PSD-14 / MPC-ESA change notice, 2022-01-25).
BASELINE_OFFSET_DN = -1000.0
BASELINE_OFFSET_INTRODUCED_AT = "04.00"


@dataclass(frozen=True)
class ReflectanceScaling:
    scale: float
    offset: float
    source: str  # "stac_raster_bands" | "baseline_derived_offset" | "baseline_derived_no_offset"

    def apply(self, digital_numbers: np.ndarray) -> np.ndarray:
        return digital_numbers.astype(np.float64) * self.scale + self.offset


def _normalized_baseline(raw: str) -> tuple[int, int]:
    """"05.12" -> (5, 12); tolerates a leading "N" (e.g. "N0512")."""
    cleaned = raw.strip().upper()
    if cleaned.startswith("N"):
        cleaned = cleaned[1:]
    if "." in cleaned:
        major_str, minor_str = cleaned.split(".", 1)
    elif len(cleaned) == 4:
        major_str, minor_str = cleaned[:2], cleaned[2:]
    else:
        raise ValueError(f"unrecognized Sentinel-2 processing baseline format: {raw!r}")
    return int(major_str), int(minor_str)


def resolve_reflectance_scaling(
    *,
    asset_extra: dict[str, Any] | None,
    item_extra: dict[str, Any] | None,
    processing_baseline: str | None,
) -> ReflectanceScaling:
    """Resolves DN->reflectance scaling for one band asset, preferring
    explicit product metadata over any hard-coded assumption.

    Order of precedence:
    1. The asset's own STAC `raster:bands[0].scale`/`.offset` (the
       projection/raster extensions commonly declare per-asset metadata for
       Sentinel-2, since bands differ in resolution/scaling reporting).
    2. The item's own `raster:bands[0].scale`/`.offset`, if the asset
       didn't carry one.
    3. The documented ESA baseline rule, keyed off `s2:processing_baseline`
       read from the item's own properties -- never assumed constant
       across products.
    """
    for extra, _label in ((asset_extra, "asset"), (item_extra, "item")):
        bands = (extra or {}).get("raster:bands")
        if isinstance(bands, list) and bands:
            band0 = bands[0]
            scale = band0.get("scale")
            offset = band0.get("offset")
            if scale is not None and offset is not None:
                if scale <= 0:
                    raise ValueError(f"invalid raster:bands scale {scale!r} (must be positive)")
                return ReflectanceScaling(
                    scale=float(scale), offset=float(offset), source="stac_raster_bands"
                )

    if not processing_baseline:
        raise ValueError(
            "no raster:bands scale/offset metadata and no s2:processing_baseline available "
            "-- cannot resolve reflectance scaling without validated product metadata"
        )

    major, minor = _normalized_baseline(processing_baseline)
    threshold_major, threshold_minor = _normalized_baseline(BASELINE_OFFSET_INTRODUCED_AT)
    has_offset = (major, minor) >= (threshold_major, threshold_minor)

    offset_dn = BASELINE_OFFSET_DN if has_offset else 0.0
    return ReflectanceScaling(
        scale=1.0 / QUANTIFICATION_VALUE,
        offset=offset_dn / QUANTIFICATION_VALUE,
        source="baseline_derived_offset" if has_offset else "baseline_derived_no_offset",
    )
