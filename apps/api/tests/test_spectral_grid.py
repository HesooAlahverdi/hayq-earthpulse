"""Tests for the shared analysis grid and windowed-read resampling
(Milestone 5C-1) -- grid alignment, nearest vs. bilinear resampling, and
nodata propagation, against purely local/synthetic data.
"""

import math

import numpy as np
import pytest

from app.services.quality.tiff_reader import AffineTransform
from app.services.spectral.grid import (
    build_analysis_grid,
    rasterize_aoi_mask,
    resample_window_to_grid,
)

ARTSVANIK_LON = 46.460532
ARTSVANIK_LAT = 39.212288


def test_grid_epsg_is_correct_utm_zone():
    grid = build_analysis_grid(lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=5, resolution_m=20)
    assert grid.epsg == 32638  # UTM zone 38N


def test_grid_is_snapped_to_resolution_and_contains_aoi():
    grid = build_analysis_grid(lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=5, resolution_m=20)
    minx, miny, maxx, maxy = grid.extent

    assert minx % 20 == 0
    assert miny % 20 == 0
    assert maxx % 20 == 0
    assert maxy % 20 == 0
    assert grid.width == round((maxx - minx) / 20)
    assert grid.height == round((maxy - miny) / 20)

    aoi_minx, aoi_miny, aoi_maxx, aoi_maxy = grid.aoi_polygon_grid_crs.bounds
    assert minx <= aoi_minx and maxx >= aoi_maxx
    assert miny <= aoi_miny and maxy >= aoi_maxy


def test_two_dates_share_the_identical_grid_object_by_construction():
    """Both dates are always resampled onto one grid instance built once --
    the "identical grid" requirement is structural, not a runtime check."""
    grid_a = build_analysis_grid(lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=5, resolution_m=20)
    grid_b = build_analysis_grid(lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=5, resolution_m=20)
    assert grid_a.epsg == grid_b.epsg
    assert grid_a.width == grid_b.width
    assert grid_a.height == grid_b.height
    assert grid_a.transform == grid_b.transform


# --- Circular AOI rasterization (square-grid-vs-circle validation fix) --


def test_aoi_mask_excludes_all_four_square_grid_corners():
    """The whole point of this fix: a 5 km *circular* AOI's rasterized
    mask must never include the corners of its square bounding grid --
    those corners are up to ~2 km further from the center than the
    circle's own radius."""
    grid = build_analysis_grid(lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=5, resolution_m=20)
    mask = rasterize_aoi_mask(grid)

    assert mask.shape == (grid.height, grid.width)
    assert not mask[0, 0]
    assert not mask[0, grid.width - 1]
    assert not mask[grid.height - 1, 0]
    assert not mask[grid.height - 1, grid.width - 1]


def test_aoi_mask_includes_the_center_pixel():
    grid = build_analysis_grid(lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=5, resolution_m=20)
    mask = rasterize_aoi_mask(grid)

    assert mask[grid.height // 2, grid.width // 2]


def test_aoi_mask_pixel_count_is_far_smaller_than_the_square_grid():
    """A circle inscribed in its bounding square covers pi/4 (~78.5%) of
    the square's area -- confirming the count is meaningfully restricted,
    not just excluding a few corner pixels."""
    grid = build_analysis_grid(lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=5, resolution_m=20)
    mask = rasterize_aoi_mask(grid)

    square_count = grid.width * grid.height
    circle_count = int(np.count_nonzero(mask))
    expected_fraction = math.pi / 4

    assert circle_count < square_count
    # Generous tolerance: the square grid is snapped outward to whole
    # pixels and isn't a perfectly tight bounding box of the circle, so
    # the true ratio is a bit below pi/4, not exactly equal to it.
    assert 0.60 < circle_count / square_count < expected_fraction + 0.05


def test_aoi_mask_matches_circle_area_within_pixel_quantization_tolerance():
    buffer_km = 5.0
    resolution_m = 20.0
    grid = build_analysis_grid(
        lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=buffer_km, resolution_m=resolution_m
    )
    mask = rasterize_aoi_mask(grid)

    expected_area_m2 = math.pi * (buffer_km * 1000) ** 2
    expected_pixel_count = expected_area_m2 / (resolution_m**2)
    actual_pixel_count = int(np.count_nonzero(mask))

    # Within ~2% of the analytic circle area -- pixel quantization at 20m
    # over a 5km-radius circle, nothing more.
    assert actual_pixel_count == pytest.approx(expected_pixel_count, rel=0.02)


def test_aoi_mask_is_identical_when_rasterized_twice():
    """Both dates must reuse the exact same rule/result -- never
    recomputed differently per date."""
    grid = build_analysis_grid(lon=ARTSVANIK_LON, lat=ARTSVANIK_LAT, buffer_km=5, resolution_m=20)
    mask_a = rasterize_aoi_mask(grid)
    mask_b = rasterize_aoi_mask(grid)
    assert np.array_equal(mask_a, mask_b)


def _identity_grid(resolution_m=10.0, width=10, height=10, origin_x=0.0, origin_y=100.0):
    from shapely.geometry import box

    from app.services.spectral.grid import AnalysisGrid

    transform = AffineTransform(resolution_m, 0.0, origin_x, 0.0, -resolution_m, origin_y)
    poly = box(
        origin_x, origin_y - height * resolution_m, origin_x + width * resolution_m, origin_y
    )
    return AnalysisGrid(
        epsg=32638,
        transform=transform,
        width=width,
        height=height,
        resolution_m=resolution_m,
        aoi_polygon_wgs84=poly,
        aoi_polygon_grid_crs=poly,
    )


def test_nearest_resample_identity_grid_matches_source_exactly():
    grid = _identity_grid()
    source = (np.arange(100) % 12).reshape(10, 10).astype(np.uint8)

    values, valid = resample_window_to_grid(
        source,
        source_transform=grid.transform,
        source_epsg=grid.epsg,
        window_row_start=0,
        window_col_start=0,
        grid=grid,
        method="nearest",
        source_nodata=255,
    )

    assert np.all(valid)
    assert np.array_equal(values, source.astype(np.float64))


def test_bilinear_resample_identity_grid_matches_source_exactly():
    grid = _identity_grid()
    source = np.linspace(0, 1000, 100).reshape(10, 10)

    values, valid = resample_window_to_grid(
        source,
        source_transform=grid.transform,
        source_epsg=grid.epsg,
        window_row_start=0,
        window_col_start=0,
        grid=grid,
        method="bilinear",
        source_nodata=-9999,
    )

    assert np.all(valid)
    assert np.allclose(values, source)


def test_bilinear_resample_at_finer_target_resolution_interpolates_midpoints():
    """A 2x finer target grid over a simple column ramp should land exactly
    on the linearly-interpolated values at two comfortably-interior target
    pixels (away from every source edge, so only the interpolation itself
    is under test, not edge/extrapolation handling)."""
    from shapely.geometry import box

    from app.services.spectral.grid import AnalysisGrid

    source_res = 20.0
    # 4x4, row-invariant column ramp: 0, 0, 100, 100.
    source = np.tile(np.array([0.0, 0.0, 100.0, 100.0]), (4, 1))
    source_transform = AffineTransform(source_res, 0.0, 0.0, 0.0, -source_res, 80.0)

    target_res = 10.0
    target_transform = AffineTransform(target_res, 0.0, 0.0, 0.0, -target_res, 80.0)
    poly = box(0, 0, 80, 80)
    grid = AnalysisGrid(
        epsg=32638,
        transform=target_transform,
        width=8,
        height=8,
        resolution_m=target_res,
        aoi_polygon_wgs84=poly,
        aoi_polygon_grid_crs=poly,
    )

    values, valid = resample_window_to_grid(
        source,
        source_transform=source_transform,
        source_epsg=grid.epsg,
        window_row_start=0,
        window_col_start=0,
        grid=grid,
        method="bilinear",
        source_nodata=-9999,
    )

    # Row 4 is comfortably interior (row0=1, row1=2, both in [0,3]).
    # Target col 3 (x=35) sits a quarter of the way from source col 1 (value
    # 0) to source col 2 (value 100); target col 4 (x=45) sits three
    # quarters of the way -- both comfortably interior on columns too.
    assert valid[4, 3] and valid[4, 4]
    assert values[4, 3] == pytest.approx(25.0)
    assert values[4, 4] == pytest.approx(75.0)


def test_resample_marks_nodata_pixels_invalid_and_never_blends_them():
    grid = _identity_grid(resolution_m=10.0, width=4, height=4, origin_x=0.0, origin_y=40.0)
    source = np.full((4, 4), 500.0)
    source[1, 1] = 0.0  # nodata

    values, valid = resample_window_to_grid(
        source,
        source_transform=grid.transform,
        source_epsg=grid.epsg,
        window_row_start=0,
        window_col_start=0,
        grid=grid,
        method="bilinear",
        source_nodata=0.0,
    )

    # The exact source pixel (1,1) is nodata -- itself invalid.
    assert not valid[1, 1]
    assert np.isnan(values[1, 1])
    # Nowhere does a neighboring nodata pixel silently blend into a
    # seemingly valid interpolated value: every remaining pixel is either
    # untouched (500) or also invalid, never some blended in-between value
    # like 250 or 375.
    finite_values = values[valid]
    assert np.all(finite_values == 500.0)


def test_resample_out_of_bounds_target_pixels_are_invalid():
    grid = _identity_grid(resolution_m=10.0, width=6, height=6, origin_x=0.0, origin_y=60.0)
    source = np.full((4, 4), 7.0)  # smaller than the grid's own extent
    source_transform = AffineTransform(10.0, 0.0, 0.0, 0.0, -10.0, 60.0)

    values, valid = resample_window_to_grid(
        source,
        source_transform=source_transform,
        source_epsg=grid.epsg,
        window_row_start=0,
        window_col_start=0,
        grid=grid,
        method="nearest",
        source_nodata=-1,
    )

    assert valid[0, 0]  # within the 4x4 source window
    assert not valid[5, 5]  # outside the 4x4 source window
