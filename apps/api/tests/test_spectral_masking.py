"""Tests for the SCL-based analysis exclusion mask."""

import numpy as np

from app.services.spectral.masking import MASK_DEFINITION, build_scl_exclusion_mask


def test_mask_definition_covers_exactly_the_documented_classes():
    assert MASK_DEFINITION == {
        "no_data": [0],
        "saturated_defective": [1],
        "cloud_shadow": [3],
        "medium_cloud": [8],
        "high_cloud": [9],
        "cirrus": [10],
        "snow_ice": [11],
    }


def test_excluded_classes_are_masked_out():
    scl = np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]).reshape(1, 12)
    valid = np.ones_like(scl, dtype=bool)

    mask = build_scl_exclusion_mask(scl, valid)

    expected = np.array(
        [False, False, True, False, True, True, True, True, False, False, False, False]
    ).reshape(1, 12)
    assert np.array_equal(mask, expected)


def test_grid_invalid_pixels_stay_masked_regardless_of_scl_class():
    scl = np.array([[4, 4]])  # vegetation, would otherwise be kept
    valid = np.array([[True, False]])  # second pixel invalid from resampling

    mask = build_scl_exclusion_mask(scl, valid)

    assert mask[0, 0]
    assert not mask[0, 1]


def test_shape_mismatch_raises():
    import pytest

    with pytest.raises(ValueError, match="same shape"):
        build_scl_exclusion_mask(np.zeros((2, 2)), np.ones((3, 3), dtype=bool))
