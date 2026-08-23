"""Builds one identical analysis grid over a site's search AOI and resamples
windowed source-raster reads onto it.

The grid is built in the local UTM zone (meters), snapped outward to whole
`resolution_m` steps, so every band -- regardless of its native resolution
(10 m for B02/B03/B04/B08, 20 m for B11/B12/SCL) -- lands on exactly the
same pixel grid before any index is computed. See docs/spectral-comparison.md
"Grid and resampling".
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pyproj import Transformer
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform as shapely_transform

from app.core.geometry_utils import build_circular_aoi, utm_epsg_for_lonlat
from app.services.quality.tiff_reader import AffineTransform

ResampleMethod = Literal["nearest", "bilinear"]


@dataclass(frozen=True)
class AnalysisGrid:
    """One identical north-up pixel grid, in `epsg`, that every band from
    every date is resampled onto before any index is computed.
    """

    epsg: int
    transform: AffineTransform
    width: int
    height: int
    resolution_m: float
    aoi_polygon_wgs84: BaseGeometry
    aoi_polygon_grid_crs: BaseGeometry

    @property
    def extent(self) -> tuple[float, float, float, float]:
        """(minx, miny, maxx, maxy) in `epsg`."""
        minx = self.transform.c
        maxy = self.transform.f
        maxx = minx + self.width * self.transform.a
        miny = maxy + self.height * self.transform.e  # transform.e is negative
        return minx, miny, maxx, maxy

    def to_dict(self) -> dict:
        minx, miny, maxx, maxy = self.extent
        return {
            "target_crs": f"EPSG:{self.epsg}",
            "resolution_m": self.resolution_m,
            "width": self.width,
            "height": self.height,
            "extent": {"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy},
            "origin": {"x": self.transform.c, "y": self.transform.f},
        }


def build_analysis_grid(
    *, lon: float, lat: float, buffer_km: float, resolution_m: float
) -> AnalysisGrid:
    """Builds the shared analysis grid: a `resolution_m`-pixel UTM grid
    covering the bounding box of the `buffer_km` search AOI around
    (lon, lat), snapped outward so the AOI is fully contained.
    """
    if resolution_m <= 0:
        raise ValueError("resolution_m must be positive")

    epsg = utm_epsg_for_lonlat(lon, lat)
    aoi_geometry_wgs84 = build_circular_aoi(lon, lat, buffer_km)
    from shapely.geometry import shape

    aoi_wgs84 = shape(aoi_geometry_wgs84)

    to_grid_crs = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True).transform
    aoi_grid_crs = shapely_transform(to_grid_crs, aoi_wgs84)

    minx, miny, maxx, maxy = aoi_grid_crs.bounds
    minx = math.floor(minx / resolution_m) * resolution_m
    miny = math.floor(miny / resolution_m) * resolution_m
    maxx = math.ceil(maxx / resolution_m) * resolution_m
    maxy = math.ceil(maxy / resolution_m) * resolution_m

    width = int(round((maxx - minx) / resolution_m))
    height = int(round((maxy - miny) / resolution_m))
    transform = AffineTransform(resolution_m, 0.0, minx, 0.0, -resolution_m, maxy)

    return AnalysisGrid(
        epsg=epsg,
        transform=transform,
        width=width,
        height=height,
        resolution_m=resolution_m,
        aoi_polygon_wgs84=aoi_wgs84,
        aoi_polygon_grid_crs=aoi_grid_crs,
    )


def grid_cell_centers(grid: AnalysisGrid) -> tuple[np.ndarray, np.ndarray]:
    """Returns (xx, yy), each shape (height, width): the grid-CRS coordinate
    of every output pixel's center.
    """
    cols = np.arange(grid.width) + 0.5
    rows = np.arange(grid.height) + 0.5
    xs = grid.transform.c + cols * grid.transform.a
    ys = grid.transform.f + rows * grid.transform.e
    return np.meshgrid(xs, ys)


AOI_PIXEL_INCLUSION_RULE = "pixel_center_within_aoi_polygon"


def rasterize_aoi_mask(grid: AnalysisGrid) -> np.ndarray:
    """Rasterizes the actual circular search-AOI polygon onto `grid`,
    returning a boolean array (`grid.height`, `grid.width`), `True` only
    where the pixel *center* falls inside the AOI polygon (documented as
    `AOI_PIXEL_INCLUSION_RULE`) -- the same pixel-center-in-polygon test
    Milestone 5B-1 uses (`shapely.contains_xy`, see
    app/services/quality/assessment.py), applied once here and reused
    identically for both the before and after date so neither date can
    drift onto a different AOI mask.

    This is the actual 5 km circle, not its square bounding grid: the
    corners of `grid` (its bounding square) are always `False` here.
    """
    from shapely import contains_xy

    xx, yy = grid_cell_centers(grid)
    return contains_xy(grid.aoi_polygon_grid_crs, xx, yy)


def resample_window_to_grid(
    source_window: np.ndarray,
    *,
    source_transform: AffineTransform,
    source_epsg: int,
    window_row_start: int,
    window_col_start: int,
    grid: AnalysisGrid,
    method: ResampleMethod,
    source_nodata: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Resamples a windowed source-raster read onto `grid`.

    `source_window` is the array returned by
    `app.services.quality.tiff_reader.read_window`, starting at
    (`window_row_start`, `window_col_start`) in the *full* source raster's
    own pixel space. `source_transform`/`source_epsg` describe that full
    raster's own affine transform and CRS (per-band -- Sentinel-2 10 m and
    20 m bands use different transforms even within the same tile/scene).

    Returns `(values, valid_mask)`, both shape `(grid.height, grid.width)`:
    `values` is `float64` (nodata pixels left as `nan`), `valid_mask` is
    `bool`. `method="nearest"` is used for the categorical SCL layer;
    `method="bilinear"` is used for continuous reflectance bands -- a
    bilinear output pixel is only valid if *all four* contributing source
    pixels are valid (in-bounds and not nodata), so nodata never silently
    blends into a valid-looking value at a boundary.
    """
    xx, yy = grid_cell_centers(grid)

    if source_epsg != grid.epsg:
        transformer = Transformer.from_crs(
            f"EPSG:{grid.epsg}", f"EPSG:{source_epsg}", always_xy=True
        )
        sx, sy = transformer.transform(xx, yy)
    else:
        sx, sy = xx, yy

    full_col = (sx - source_transform.c) / source_transform.a
    full_row = (sy - source_transform.f) / source_transform.e
    local_col = full_col - window_col_start
    local_row = full_row - window_row_start

    src_height, src_width = source_window.shape
    values = np.full((grid.height, grid.width), np.nan, dtype=np.float64)
    valid = np.zeros((grid.height, grid.width), dtype=bool)

    if method == "nearest":
        col_idx = np.floor(local_col).astype(np.int64)
        row_idx = np.floor(local_row).astype(np.int64)
        in_bounds = (col_idx >= 0) & (col_idx < src_width) & (row_idx >= 0) & (row_idx < src_height)
        safe_row = np.where(in_bounds, row_idx, 0)
        safe_col = np.where(in_bounds, col_idx, 0)
        sampled = source_window[safe_row, safe_col].astype(np.float64)
        not_nodata = sampled != source_nodata
        valid = in_bounds & not_nodata
        values = np.where(valid, sampled, np.nan)
        return values, valid

    if method != "bilinear":
        raise ValueError(f"unknown resample method {method!r}")

    col_f = local_col - 0.5
    row_f = local_row - 0.5
    col0 = np.floor(col_f).astype(np.int64)
    row0 = np.floor(row_f).astype(np.int64)
    col1 = col0 + 1
    row1 = row0 + 1
    wc = col_f - col0
    wr = row_f - row0

    def _in_bounds(r: np.ndarray, c: np.ndarray) -> np.ndarray:
        return (r >= 0) & (r < src_height) & (c >= 0) & (c < src_width)

    def _sample(r: np.ndarray, c: np.ndarray) -> np.ndarray:
        safe_r = np.clip(r, 0, src_height - 1)
        safe_c = np.clip(c, 0, src_width - 1)
        return source_window[safe_r, safe_c].astype(np.float64)

    # Each corner's weight (top-left/top-right/bottom-left/bottom-right).
    # A corner with exactly zero weight (the target pixel center lands
    # exactly on a source row/column, e.g. the raster's own last row/col)
    # contributes nothing to the interpolated value, so it is exempted
    # from the in-bounds/nodata requirement below -- only a corner that
    # actually contributes can invalidate the pixel.
    corner_specs = [
        ("v00", row0, col0, (1 - wc) * (1 - wr)),
        ("v01", row0, col1, wc * (1 - wr)),
        ("v10", row1, col0, (1 - wc) * wr),
        ("v11", row1, col1, wc * wr),
    ]

    all_ok = np.ones(local_col.shape, dtype=bool)
    sampled_by_name: dict[str, np.ndarray] = {}
    for name, r, c, weight in corner_specs:
        sampled = _sample(r, c)
        ok = _in_bounds(r, c) & (sampled != source_nodata)
        contributes = weight != 0
        all_ok &= ~contributes | ok
        sampled_by_name[name] = sampled

    v00 = sampled_by_name["v00"]
    v01 = sampled_by_name["v01"]
    v10 = sampled_by_name["v10"]
    v11 = sampled_by_name["v11"]

    top = v00 * (1 - wc) + v01 * wc
    bottom = v10 * (1 - wc) + v11 * wc
    interpolated = top * (1 - wr) + bottom * wr

    values = np.where(all_ok, interpolated, np.nan)
    return values, all_ok
