"""Tests for descriptive statistics -- deterministic, and never labeling a
difference as anything other than `DIFFERENCE_LABEL`."""

import numpy as np
import pytest

from app.services.spectral.statistics import (
    DIFFERENCE_LABEL,
    compare_before_after,
    compute_descriptive_stats,
)

_PROHIBITED_WORDS = (
    "contamination",
    "leakage",
    "vegetation damage",
    "water expansion",
    "tailings movement",
    "anomaly",
    "risk",
)


def test_difference_label_never_contains_prohibited_words():
    lowered = DIFFERENCE_LABEL.lower()
    for word in _PROHIBITED_WORDS:
        assert word not in lowered
    assert DIFFERENCE_LABEL == "observed spectral differences within the exploratory search AOI"


def test_descriptive_stats_are_deterministic_and_correct():
    values = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])

    stats_a = compute_descriptive_stats(values)
    stats_b = compute_descriptive_stats(values.copy())

    assert stats_a == stats_b
    assert stats_a.valid_pixel_count == 10
    assert stats_a.median == pytest.approx(5.5)
    assert stats_a.mean == pytest.approx(5.5)
    assert stats_a.std == pytest.approx(np.std(values))
    assert stats_a.p5 == pytest.approx(np.percentile(values, 5))
    assert stats_a.p95 == pytest.approx(np.percentile(values, 95))


def test_descriptive_stats_empty_input_reports_zero_not_crashes():
    stats = compute_descriptive_stats(np.array([]))
    assert stats.valid_pixel_count == 0
    assert stats.median is None
    assert stats.mean is None


def test_descriptive_stats_ignores_non_finite_values():
    values = np.array([1.0, 2.0, np.nan, np.inf, 3.0])
    stats = compute_descriptive_stats(values)
    assert stats.valid_pixel_count == 3
    assert stats.median == pytest.approx(2.0)


def test_compare_before_after_reports_median_difference():
    before = np.array([1.0, 2.0, 3.0])
    after = np.array([4.0, 5.0, 6.0])

    comparison = compare_before_after(before, after)

    assert comparison.median_difference == pytest.approx(3.0)
    assert comparison.label == DIFFERENCE_LABEL


def test_compare_before_after_robust_effect_size_is_none_for_zero_variance():
    before = np.full(5, 2.0)
    after = np.full(5, 2.0)

    comparison = compare_before_after(before, after)

    assert comparison.median_difference == pytest.approx(0.0)
    assert comparison.robust_effect_size is None


def test_compare_before_after_robust_effect_size_is_computed_when_variance_exists():
    rng = np.random.default_rng(42)
    before = rng.normal(loc=0.0, scale=1.0, size=200)
    after = rng.normal(loc=2.0, scale=1.0, size=200)

    comparison = compare_before_after(before, after)

    assert comparison.robust_effect_size is not None
    # A ~2-sigma shift should produce a clearly positive, roughly
    # order-1 effect size -- not asserting an exact value (this is a
    # robust MAD-based estimator, not the classic Cohen's d), just a
    # sane, deterministic range for a fixed seed.
    assert 1.0 < comparison.robust_effect_size < 3.0


def test_compare_before_after_deterministic_across_repeated_calls():
    rng = np.random.default_rng(7)
    before = rng.normal(size=50)
    after = rng.normal(loc=0.5, size=50)

    first = compare_before_after(before, after)
    second = compare_before_after(before.copy(), after.copy())

    assert first.median_difference == second.median_difference
    assert first.robust_effect_size == second.robust_effect_size


def test_compare_before_after_empty_date_reports_none_not_crash():
    comparison = compare_before_after(np.array([]), np.array([1.0, 2.0]))
    assert comparison.median_difference is None
    assert comparison.robust_effect_size is None
    assert comparison.before.valid_pixel_count == 0
