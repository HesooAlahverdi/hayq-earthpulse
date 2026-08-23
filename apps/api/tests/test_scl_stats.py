import numpy as np
import pytest

from app.services.quality.scl_stats import compute_scl_stats


def test_class_counting_and_fractions():
    # 10x10 window, all inside AOI. 40 vegetation(4), 20 medium cloud(8),
    # 10 high cloud(9), 10 cirrus(10), 10 snow(11), 10 cloud shadow(3).
    values = np.full((10, 10), 4, dtype=np.uint8)
    values[0:2, :] = 8  # 20 medium cloud
    values[2:3, :] = 9  # 10 high cloud
    values[3:4, :] = 10  # 10 cirrus
    values[4:5, :] = 11  # 10 snow/ice
    values[5:6, :] = 3  # 10 cloud shadow
    mask = np.ones((10, 10), dtype=bool)

    stats = compute_scl_stats(values, mask)

    assert stats.total_pixels == 100
    assert stats.valid_pixels == 100  # no class-0 pixels
    assert stats.class_counts["4"] == 40
    assert stats.class_counts["8"] == 20
    assert stats.class_counts["9"] == 10
    assert stats.class_counts["10"] == 10
    assert stats.class_counts["11"] == 10
    assert stats.class_counts["3"] == 10

    assert stats.medium_cloud_fraction == pytest.approx(0.20)
    assert stats.high_cloud_fraction == pytest.approx(0.10)
    assert stats.cirrus_fraction == pytest.approx(0.10)
    assert stats.snow_ice_fraction == pytest.approx(0.10)
    assert stats.cloud_shadow_fraction == pytest.approx(0.10)
    assert stats.combined_obstructed_fraction == pytest.approx(0.60)
    assert stats.clear_observation_fraction == pytest.approx(0.40)
    assert stats.no_data_fraction == pytest.approx(0.0)


def test_no_data_pixels_excluded_from_valid_pixel_denominator():
    values = np.full((10, 10), 4, dtype=np.uint8)
    values[0:5, :] = 0  # 50 no-data pixels
    values[5:6, :] = 8  # 10 medium cloud (of the 50 remaining valid pixels)
    mask = np.ones((10, 10), dtype=bool)

    stats = compute_scl_stats(values, mask)

    assert stats.total_pixels == 100
    assert stats.class_counts["0"] == 50
    assert stats.valid_pixels == 50
    assert stats.no_data_fraction == pytest.approx(0.5)
    # medium cloud fraction is of VALID pixels (50), not total (100).
    assert stats.medium_cloud_fraction == pytest.approx(10 / 50)


def test_all_no_data_window_reports_zero_fractions_not_a_crash():
    values = np.zeros((5, 5), dtype=np.uint8)
    mask = np.ones((5, 5), dtype=bool)

    stats = compute_scl_stats(values, mask)

    assert stats.total_pixels == 25
    assert stats.valid_pixels == 0
    assert stats.no_data_fraction == 1.0
    assert stats.combined_obstructed_fraction == 0.0
    assert stats.clear_observation_fraction == 0.0


def test_aoi_mask_excludes_pixels_outside_the_circular_aoi():
    # A 4x4 window where only the top-left 2x2 quadrant is "inside" the AOI
    # (simulating a circular AOI mask that doesn't cover the full
    # rectangular bounding window).
    values = np.array(
        [
            [4, 4, 8, 8],
            [4, 4, 8, 8],
            [9, 9, 4, 4],
            [9, 9, 4, 4],
        ],
        dtype=np.uint8,
    )
    mask = np.array(
        [
            [True, True, False, False],
            [True, True, False, False],
            [False, False, False, False],
            [False, False, False, False],
        ]
    )

    stats = compute_scl_stats(values, mask)

    assert stats.total_pixels == 4  # only the top-left quadrant
    assert stats.valid_pixels == 4
    assert stats.class_counts["4"] == 4
    assert stats.class_counts["8"] == 0  # excluded by the AOI mask
    assert stats.clear_observation_fraction == 1.0


def test_combined_obstructed_and_clear_observation_always_sum_to_one_when_valid():
    values = np.array([[3, 8, 9, 10, 11, 4, 6, 2]], dtype=np.uint8)
    mask = np.ones((1, 8), dtype=bool)

    stats = compute_scl_stats(values, mask)

    total = stats.combined_obstructed_fraction + stats.clear_observation_fraction
    assert total == pytest.approx(1.0)


def test_mismatched_shapes_raise():
    with pytest.raises(ValueError, match="same shape"):
        compute_scl_stats(np.zeros((2, 2), dtype=np.uint8), np.ones((3, 3), dtype=bool))
