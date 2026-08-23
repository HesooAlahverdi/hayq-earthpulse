"""Tests for Sentinel-2 reflectance scaling resolution -- must prefer
explicit product metadata over any hard-coded constant, and must derive
the ESA baseline-offset rule only from the product's own
`s2:processing_baseline`, never assume it.
"""

import pytest

from app.services.spectral.reflectance import (
    BASELINE_OFFSET_DN,
    QUANTIFICATION_VALUE,
    resolve_reflectance_scaling,
)


def test_prefers_asset_level_raster_bands_metadata():
    scaling = resolve_reflectance_scaling(
        asset_extra={"raster:bands": [{"scale": 0.0001, "offset": -0.1}]},
        item_extra={"raster:bands": [{"scale": 0.5, "offset": 0.5}]},  # would be wrong if used
        processing_baseline="05.12",
    )
    assert scaling.scale == pytest.approx(0.0001)
    assert scaling.offset == pytest.approx(-0.1)
    assert scaling.source == "stac_raster_bands"


def test_falls_back_to_item_level_raster_bands_metadata():
    scaling = resolve_reflectance_scaling(
        asset_extra={},
        item_extra={"raster:bands": [{"scale": 0.0001, "offset": -0.1}]},
        processing_baseline="05.12",
    )
    assert scaling.scale == pytest.approx(0.0001)
    assert scaling.offset == pytest.approx(-0.1)
    assert scaling.source == "stac_raster_bands"


def test_baseline_at_or_above_0400_applies_boa_add_offset():
    scaling = resolve_reflectance_scaling(
        asset_extra=None, item_extra=None, processing_baseline="05.12"
    )
    assert scaling.scale == pytest.approx(1.0 / QUANTIFICATION_VALUE)
    assert scaling.offset == pytest.approx(BASELINE_OFFSET_DN / QUANTIFICATION_VALUE)
    assert scaling.source == "baseline_derived_offset"

    # DN=1000 at baseline 05.12 -> reflectance exactly 0.0 (the whole point
    # of the -1000 additive offset introduced at baseline 04.00).
    import numpy as np

    assert scaling.apply(np.array([1000.0]))[0] == pytest.approx(0.0)


def test_baseline_below_0400_has_no_offset():
    scaling = resolve_reflectance_scaling(
        asset_extra=None, item_extra=None, processing_baseline="02.10"
    )
    assert scaling.offset == pytest.approx(0.0)
    assert scaling.source == "baseline_derived_no_offset"

    import numpy as np

    assert scaling.apply(np.array([1000.0]))[0] == pytest.approx(0.1)


def test_baseline_exactly_at_threshold_gets_offset():
    scaling = resolve_reflectance_scaling(
        asset_extra=None, item_extra=None, processing_baseline="04.00"
    )
    assert scaling.source == "baseline_derived_offset"


def test_no_metadata_and_no_baseline_raises_rather_than_guessing():
    with pytest.raises(ValueError, match="cannot resolve reflectance scaling"):
        resolve_reflectance_scaling(asset_extra=None, item_extra=None, processing_baseline=None)


def test_invalid_raster_bands_scale_raises():
    with pytest.raises(ValueError, match="invalid raster:bands scale"):
        resolve_reflectance_scaling(
            asset_extra={"raster:bands": [{"scale": -1.0, "offset": 0.0}]},
            item_extra=None,
            processing_baseline="05.12",
        )


def test_n_prefixed_baseline_format_is_tolerated():
    scaling = resolve_reflectance_scaling(
        asset_extra=None, item_extra=None, processing_baseline="N0512"
    )
    assert scaling.source == "baseline_derived_offset"
