"""Tests for spectral index formulas -- safe division, range bounds, and
that this module never labels a value as anything other than the formula
result."""

import numpy as np
import pytest

from app.services.spectral.indices import (
    compute_indices,
    safe_normalized_difference,
    validate_index_range,
)


def test_ndvi_formula_matches_standard_definition():
    b08 = np.array([[0.5]])
    b04 = np.array([[0.1]])
    valid = np.array([[True]])

    result, result_valid = safe_normalized_difference(b08, b04, valid)

    assert result_valid[0, 0]
    assert result[0, 0] == pytest.approx((0.5 - 0.1) / (0.5 + 0.1))


def test_division_by_zero_denominator_yields_nan_not_a_crash():
    a = np.array([[0.0, 1.0]])
    b = np.array([[0.0, -1.0]])  # first pair: 0/0; second pair: sums to 0 too
    valid = np.array([[True, True]])

    result, result_valid = safe_normalized_difference(a, b, valid)

    assert not result_valid[0, 0]
    assert np.isnan(result[0, 0])
    assert not result_valid[0, 1]
    assert np.isnan(result[0, 1])


def test_invalid_input_pixels_are_never_computed():
    a = np.array([[1.0, 1.0]])
    b = np.array([[0.5, 0.5]])
    valid = np.array([[True, False]])

    result, result_valid = safe_normalized_difference(a, b, valid)

    assert result_valid[0, 0] and not result_valid[0, 1]
    assert np.isnan(result[0, 1])


def test_no_runtime_warning_on_divide_by_zero(recwarn):
    a = np.zeros((5, 5))
    b = np.zeros((5, 5))
    valid = np.ones((5, 5), dtype=bool)

    safe_normalized_difference(a, b, valid)

    assert not any(issubclass(w.category, RuntimeWarning) for w in recwarn.list)


def test_compute_indices_returns_all_five_formulas():
    shape = (2, 2)
    bands = {name: np.full(shape, 0.3) for name in ("B03", "B04", "B08", "B11", "B12")}
    bands["B08"] = np.full(shape, 0.5)
    valid = np.ones(shape, dtype=bool)

    result = compute_indices(bands, valid)

    assert set(result.keys()) == {"NDVI", "NDWI", "MNDWI", "NDMI", "NBR"}
    ndvi, ndvi_valid = result["NDVI"]
    assert np.all(ndvi_valid)
    assert ndvi[0, 0] == pytest.approx((0.5 - 0.3) / (0.5 + 0.3))


def test_compute_indices_missing_band_raises():
    with pytest.raises(ValueError, match="missing required bands"):
        compute_indices({"B03": np.zeros((1, 1))}, np.ones((1, 1), dtype=bool))


def test_validate_index_range_all_within_bounds():
    values = np.array([[-1.0, 0.0, 1.0, 0.5]])
    valid = np.array([[True, True, True, True]])

    validation = validate_index_range(values, valid)

    assert validation.all_in_range
    assert validation.checked_count == 4
    assert validation.max_abs_value == pytest.approx(1.0)


def test_validate_index_range_flags_out_of_range_without_crashing():
    values = np.array([[1.5, 0.2]])
    valid = np.array([[True, True]])

    validation = validate_index_range(values, valid)

    assert not validation.all_in_range
    assert validation.out_of_range_count == 1


def test_validate_index_range_empty_input_is_reported_not_crashed():
    values = np.zeros((2, 2))
    valid = np.zeros((2, 2), dtype=bool)

    validation = validate_index_range(values, valid)

    assert validation.checked_count == 0
    assert validation.all_in_range
    assert validation.max_abs_value is None
