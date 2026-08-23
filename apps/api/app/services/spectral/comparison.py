"""Exploratory spectral comparison orchestration (Milestone 5C-1).

For a fixed, caller-specified same-relative-orbit before/after Sentinel-2
L2A scene pair already catalogued by Milestone 5A, this module: (1) matches
each Copernicus scene to its Microsoft Planetary Computer counterpart
(reusing the Milestone 5B-1 matching rule), (2) reads only the minimum
windowed COG data for B02/B03/B04/B08/B11/B12/SCL covering the site's
search AOI, (3) resamples every band onto one identical 20 m analysis grid,
(4) applies Sentinel-2 reflectance scaling resolved from product metadata,
(5) masks no-data/saturated/cloud/cirrus/snow-ice pixels via SCL, (6)
computes NDVI/NDWI/MNDWI/NDMI/NBR for both dates, (7) computes descriptive
statistics only, and (8) writes temporary preview PNGs.

This module computes no environmental, pollution, stability, leakage, or
safety conclusion, and never labels a before/after difference as anything
other than `app.services.spectral.statistics.DIFFERENCE_LABEL`. See
docs/spectral-comparison.md.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import httpx
import numpy as np
from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import MultiPolygon, mapping
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.monitoring_site import MonitoringSite
from app.models.satellite import SatelliteScene
from app.models.spectral_comparison import SpectralComparisonRun, SpectralComparisonStatus
from app.repositories.satellite import SatelliteSceneRepository
from app.schemas.stac import StacItem
from app.services.quality.matching import (
    MatchCandidate,
    MatchResult,
    extract_mgrs_tile,
    match_scene_to_candidates,
)
from app.services.quality.tiff_reader import (
    AffineTransform,
    HttpRangeSource,
    RangeSource,
    UnsupportedTiffError,
    compute_pixel_window,
    parse_tiff_ifd,
    read_window,
)
from app.services.quality.url_redaction import strip_query
from app.services.spectral.grid import (
    AOI_PIXEL_INCLUSION_RULE,
    AnalysisGrid,
    ResampleMethod,
    build_analysis_grid,
    rasterize_aoi_mask,
    resample_window_to_grid,
)
from app.services.spectral.indices import INDEX_FORMULAS, compute_indices, validate_index_range
from app.services.spectral.masking import MASK_DEFINITION, build_scl_exclusion_mask
from app.services.spectral.preview import (
    CaptionInfo,
    apply_aoi_overlay,
    compose_panel_with_caption,
    diverging_colormap,
    make_rgb_composite,
    percentile_stretch_range,
    valid_mask_image,
    write_png,
)
from app.services.spectral.reflectance import ReflectanceScaling, resolve_reflectance_scaling
from app.services.spectral.statistics import DIFFERENCE_LABEL, compare_before_after
from app.services.stac.base import StacClient, StacProviderError, StacSearchParams
from app.services.stac.factory import build_client

ALGORITHM_NAME = "Sentinel-2 L2A NDVI/NDWI/MNDWI/NDMI/NBR exploratory spectral comparison"
ALGORITHM_VERSION = "5C-1.0"
REFLECTANCE_BAND_NAMES = ("B02", "B03", "B04", "B08", "B11", "B12")
ALL_BAND_NAMES = (*REFLECTANCE_BAND_NAMES, "SCL")
REQUIRED_RELATIVE_ORBIT_MATCH_MSG = (
    "before and after scenes must share the same relative orbit "
    "(same-relative-orbit pairing is required to avoid comparing across "
    "different viewing geometries)"
)

AOI_DISCLAIMER = (
    "Exploratory search AOI — not the facility boundary, impact zone, or risk zone."
)

NO_ENVIRONMENTAL_CONCLUSION_DISCLAIMER = (
    "These results do not establish pollution, leakage, structural instability, "
    "environmental damage, or safety conditions."
)

# Fixed, non-derived caveats about this pipeline's methodology -- stored
# verbatim on every persisted run so a consumer of the data (API, frontend)
# never has to separately know or reconstruct why "descriptive statistics
# only" is the right framing.
SCIENTIFIC_LIMITATIONS = [
    "SCL is Sen2Cor's own algorithmic cloud/shadow/snow classification, not ground truth.",
    "Before/after statistics compare each date's own valid-pixel population "
    "independently (median/percentiles/effect size), not spatially paired per-pixel "
    "values, except in the difference preview images.",
    "The AOI is a search circle around the site's registered point, not the facility's "
    "actual footprint or boundary.",
    "No atmospheric or BRDF adjustment is applied beyond what the Sentinel-2 L2A "
    "product itself already includes.",
    "The robust effect size is an exploratory descriptive measure, not a statistical "
    "significance test.",
]

SignFn = Callable[[str], tuple[str, str]]
RangeSourceFactory = Callable[[str], RangeSource]

Status = Literal["completed", "failed"]


def _extra(properties: Any, key: str) -> Any:
    return (properties.model_extra or {}).get(key)


class SpectralComparisonError(Exception):
    """Raised for a caller/setup error (missing scene, orbit mismatch,
    control-scene misuse) -- distinct from a mid-read failure, which is
    instead captured as a `status: "failed"` report."""


@dataclass
class BandGridResult:
    band: str
    values: np.ndarray  # resampled onto the analysis grid; DN for SCL, reflectance for others
    valid: np.ndarray
    bytes_read: int
    stable_asset_url: str
    native_resolution_m: float
    resample_method: ResampleMethod
    reflectance_scaling: ReflectanceScaling | None


@dataclass
class SceneReadResult:
    scene: SatelliteScene
    matched_item_id: str
    match: MatchResult
    bands: dict[str, BandGridResult]
    valid_mask: np.ndarray
    total_bytes_read: int


@dataclass
class IndexComparisonResult:
    name: str
    formula: str
    before: dict[str, Any]
    after: dict[str, Any]
    median_difference: float | None
    robust_effect_size: float | None
    label: str
    denominator_zero_count_before: int
    denominator_zero_count_after: int
    range_validation_before: dict[str, Any]
    range_validation_after: dict[str, Any]


@dataclass
class SpectralComparisonReport:
    site_slug: str
    before_item_id: str
    after_item_id: str
    control_item_id: str | None
    algorithm_name: str
    algorithm_version: str
    aoi_label: str
    target_resolution_m: float
    dry_run: bool
    persisted: bool
    status: Status
    error_message: str | None
    grid: dict[str, Any]
    mask_definition: dict[str, Any]
    band_definitions: dict[str, Any]
    processing_parameters: dict[str, Any]
    total_bytes_read: int
    bytes_read_by_band: dict[str, int]
    valid_pixel_stats: dict[str, Any]
    index_comparisons: list[dict[str, Any]]
    preview_paths: dict[str, str]
    run_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _failed_report(
    *,
    site_slug: str,
    before_item_id: str,
    after_item_id: str,
    control_item_id: str | None,
    aoi_label: str,
    resolution_m: float,
    dry_run: bool,
    error_message: str,
) -> SpectralComparisonReport:
    return SpectralComparisonReport(
        site_slug=site_slug,
        before_item_id=before_item_id,
        after_item_id=after_item_id,
        control_item_id=control_item_id,
        algorithm_name=ALGORITHM_NAME,
        algorithm_version=ALGORITHM_VERSION,
        aoi_label=aoi_label,
        target_resolution_m=resolution_m,
        dry_run=dry_run,
        persisted=False,
        status="failed",
        error_message=error_message,
        grid={},
        mask_definition=MASK_DEFINITION,
        band_definitions={},
        processing_parameters={},
        total_bytes_read=0,
        bytes_read_by_band={},
        valid_pixel_stats={},
        index_comparisons=[],
        preview_paths={},
    )


def _resolve_proj_metadata(item: StacItem, asset) -> tuple[int | None, list[float] | None]:
    asset_extra = asset.model_extra or {}
    epsg = asset_extra.get("proj:epsg") or _extra(item.properties, "proj:epsg")
    transform = asset_extra.get("proj:transform") or _extra(item.properties, "proj:transform")
    return epsg, transform


def _read_one_band(
    *,
    band_name: str,
    item: StacItem,
    grid: AnalysisGrid,
    sign_fn: SignFn,
    range_source_factory: RangeSourceFactory,
) -> BandGridResult:
    asset = item.assets.get(band_name)
    if asset is None:
        raise UnsupportedTiffError(f"matched item {item.id!r} has no {band_name!r} asset")

    stable_href = strip_query(asset.href)
    proj_epsg, proj_transform = _resolve_proj_metadata(item, asset)
    if not proj_epsg or not proj_transform or len(proj_transform) < 6:
        raise UnsupportedTiffError(
            f"{band_name}: missing proj:epsg/proj:transform metadata; cannot validate CRS"
        )

    signed_href, _ = sign_fn(asset.href)
    source = range_source_factory(signed_href)
    ifd = parse_tiff_ifd(source)

    if ifd.epsg is not None and ifd.epsg != proj_epsg:
        raise UnsupportedTiffError(
            f"{band_name}: raster CRS EPSG:{ifd.epsg} does not match STAC proj:epsg:{proj_epsg}"
        )

    transform = AffineTransform(*[float(v) for v in proj_transform[:6]])

    from pyproj import Transformer

    minx, miny, maxx, maxy = grid.extent
    to_source_crs = Transformer.from_crs(f"EPSG:{grid.epsg}", f"EPSG:{proj_epsg}", always_xy=True)
    corner_xs, corner_ys = to_source_crs.transform(
        [minx, maxx, minx, maxx], [miny, miny, maxy, maxy]
    )
    raster_minx, raster_maxx = min(corner_xs), max(corner_xs)
    raster_miny, raster_maxy = min(corner_ys), max(corner_ys)
    # One extra source pixel of padding on every side so a bilinear resample
    # at the grid's own edge always has real neighbors to interpolate, not
    # an artificially-clipped window.
    pad = abs(transform.a) * 2
    row_start, row_end, col_start, col_end = compute_pixel_window(
        transform,
        ifd.width,
        ifd.height,
        raster_minx - pad,
        raster_miny - pad,
        raster_maxx + pad,
        raster_maxy + pad,
    )
    window = read_window(source, ifd, row_start, row_end, col_start, col_end)

    resample_method: ResampleMethod = "nearest" if band_name == "SCL" else "bilinear"
    source_nodata = ifd.nodata if ifd.nodata is not None else 0.0
    values, valid = resample_window_to_grid(
        window,
        source_transform=transform,
        source_epsg=proj_epsg,
        window_row_start=row_start,
        window_col_start=col_start,
        grid=grid,
        method=resample_method,
        source_nodata=source_nodata,
    )

    reflectance_scaling: ReflectanceScaling | None = None
    if band_name != "SCL":
        processing_baseline = _extra(item.properties, "s2:processing_baseline")
        reflectance_scaling = resolve_reflectance_scaling(
            asset_extra=asset.model_extra,
            item_extra=item.properties.model_extra,
            processing_baseline=processing_baseline,
        )
        values = np.where(valid, reflectance_scaling.apply(values), np.nan)

    return BandGridResult(
        band=band_name,
        values=values,
        valid=valid,
        bytes_read=source.bytes_read,
        stable_asset_url=stable_href,
        native_resolution_m=abs(transform.a),
        resample_method=resample_method,
        reflectance_scaling=reflectance_scaling,
    )


def _read_scene(
    *,
    scene: SatelliteScene,
    grid: AnalysisGrid,
    aoi_mask: np.ndarray,
    match_candidates: list[MatchCandidate],
    pc_items_by_id: dict[str, StacItem],
    sign_fn: SignFn,
    range_source_factory: RangeSourceFactory,
) -> SceneReadResult:
    mgrs_tile = extract_mgrs_tile(scene.external_item_id)
    match = match_scene_to_candidates(
        copernicus_mgrs_tile=mgrs_tile,
        copernicus_platform=scene.platform or "",
        copernicus_datetime=scene.acquisition_datetime,
        aoi_polygon_wgs84=grid.aoi_polygon_wgs84,
        candidates=match_candidates,
    )
    if match.confidence != "unambiguous" or match.matched_item_id is None:
        raise SpectralComparisonError(
            f"{scene.external_item_id}: {match.reason or 'no unambiguous Planetary Computer match'}"
        )

    item = pc_items_by_id[match.matched_item_id]
    bands: dict[str, BandGridResult] = {}
    for band_name in ALL_BAND_NAMES:
        bands[band_name] = _read_one_band(
            band_name=band_name,
            item=item,
            grid=grid,
            sign_fn=sign_fn,
            range_source_factory=range_source_factory,
        )

    scl_result = bands["SCL"]
    scl_exclusion_valid = build_scl_exclusion_mask(scl_result.values, scl_result.valid)
    # final_valid_mask = circular_AOI_mask AND valid_SCL AND valid_reflectance_data
    # -- the circular AOI mask is identical for both dates (built once from
    # the shared grid, passed in), never recomputed per date.
    combined_valid = aoi_mask & scl_exclusion_valid
    for band_name in REFLECTANCE_BAND_NAMES:
        combined_valid &= bands[band_name].valid

    total_bytes_read = sum(b.bytes_read for b in bands.values())

    return SceneReadResult(
        scene=scene,
        matched_item_id=item.id,
        match=match,
        bands=bands,
        valid_mask=combined_valid,
        total_bytes_read=total_bytes_read,
    )


def _compute_index_comparisons(
    *,
    before: SceneReadResult,
    after: SceneReadResult,
) -> list[IndexComparisonResult]:
    before_bands = {name: before.bands[name].values for name in REFLECTANCE_BAND_NAMES}
    after_bands = {name: after.bands[name].values for name in REFLECTANCE_BAND_NAMES}

    before_indices = compute_indices(before_bands, before.valid_mask)
    after_indices = compute_indices(after_bands, after.valid_mask)

    results: list[IndexComparisonResult] = []
    for name, formula in INDEX_FORMULAS.items():
        before_values, before_valid = before_indices[name]
        after_values, after_valid = after_indices[name]

        comparison = compare_before_after(before_values[before_valid], after_values[after_valid])

        before_denominator = (
            before_bands[_numerator_band(name)] + before_bands[_denominator_band(name)]
        )
        after_denominator = (
            after_bands[_numerator_band(name)] + after_bands[_denominator_band(name)]
        )
        before_denom_zero = int(np.count_nonzero((before_denominator == 0) & before.valid_mask))
        after_denom_zero = int(np.count_nonzero((after_denominator == 0) & after.valid_mask))

        before_range = validate_index_range(before_values, before_valid)
        after_range = validate_index_range(after_values, after_valid)

        results.append(
            IndexComparisonResult(
                name=name,
                formula=formula,
                before=comparison.before.to_dict(),
                after=comparison.after.to_dict(),
                median_difference=comparison.median_difference,
                robust_effect_size=comparison.robust_effect_size,
                label=DIFFERENCE_LABEL,
                denominator_zero_count_before=before_denom_zero,
                denominator_zero_count_after=after_denom_zero,
                range_validation_before=asdict(before_range),
                range_validation_after=asdict(after_range),
            )
        )
    return results


# Maps each index name to the (minuend, subtrahend) band pair its formula
# subtracts/adds, so denominator-zero counts can be computed generically.
_INDEX_BAND_PAIRS = {
    "NDVI": ("B08", "B04"),
    "NDWI": ("B03", "B08"),
    "MNDWI": ("B03", "B11"),
    "NDMI": ("B08", "B11"),
    "NBR": ("B08", "B12"),
}


def _numerator_band(index_name: str) -> str:
    return _INDEX_BAND_PAIRS[index_name][0]


def _denominator_band(index_name: str) -> str:
    return _INDEX_BAND_PAIRS[index_name][1]


def _write_previews(
    *,
    before: SceneReadResult,
    after: SceneReadResult,
    index_before_after: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]],
    grid: AnalysisGrid,
    aoi_mask: np.ndarray,
    output_dir: Path,
) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {}

    before_date = before.scene.acquisition_datetime.date().isoformat()
    after_date = after.scene.acquisition_datetime.date().isoformat()
    attribution = "SOURCE: COPERNICUS / MICROSOFT PLANETARY COMPUTER (SENTINEL-2 L2A)"

    def _masked(values: np.ndarray, valid: np.ndarray) -> np.ndarray:
        return np.where(valid, values, np.nan)

    def _save(name: str, rgb: np.ndarray, title: str, dates: list[str]) -> None:
        # Every panel, uniformly: outside the actual circular AOI is
        # dimmed + made fully transparent, and the AOI's real boundary is
        # drawn as a visible outline -- centralized here so no panel can
        # be added later without this treatment.
        overlaid = apply_aoi_overlay(rgb, aoi_mask)
        info = CaptionInfo(
            title=title,
            acquisition_dates=dates,
            resolution_m=grid.resolution_m,
            source_attribution=attribution,
        )
        composed = compose_panel_with_caption(overlaid, info)
        path = output_dir / f"{name}.png"
        write_png(path, composed)
        paths[name] = str(path)

    # Stretch ranges are computed only from AOI-and-cloud-valid pixels --
    # never from the square grid's corners or any other pixel outside the
    # real 5 km circle, which would otherwise silently pull the stretch
    # toward irrelevant surrounding terrain.
    rgb_stretch = percentile_stretch_range(
        [
            _masked(before.bands["B04"].values, before.valid_mask),
            _masked(before.bands["B03"].values, before.valid_mask),
            _masked(before.bands["B02"].values, before.valid_mask),
            _masked(after.bands["B04"].values, after.valid_mask),
            _masked(after.bands["B03"].values, after.valid_mask),
            _masked(after.bands["B02"].values, after.valid_mask),
        ]
    )
    _save(
        "before_rgb",
        make_rgb_composite(
            red=before.bands["B04"].values,
            green=before.bands["B03"].values,
            blue=before.bands["B02"].values,
            valid=before.valid_mask,
            stretch=rgb_stretch,
        ),
        "TRUE COLOR (BEFORE)",
        [before_date],
    )
    _save(
        "after_rgb",
        make_rgb_composite(
            red=after.bands["B04"].values,
            green=after.bands["B03"].values,
            blue=after.bands["B02"].values,
            valid=after.valid_mask,
            stretch=rgb_stretch,
        ),
        "TRUE COLOR (AFTER)",
        [after_date],
    )

    fc_stretch = percentile_stretch_range(
        [
            _masked(before.bands["B08"].values, before.valid_mask),
            _masked(before.bands["B04"].values, before.valid_mask),
            _masked(before.bands["B03"].values, before.valid_mask),
            _masked(after.bands["B08"].values, after.valid_mask),
            _masked(after.bands["B04"].values, after.valid_mask),
            _masked(after.bands["B03"].values, after.valid_mask),
        ]
    )
    _save(
        "before_false_color",
        make_rgb_composite(
            red=before.bands["B08"].values,
            green=before.bands["B04"].values,
            blue=before.bands["B03"].values,
            valid=before.valid_mask,
            stretch=fc_stretch,
        ),
        "FALSE COLOR NIR-R-G (BEFORE)",
        [before_date],
    )
    _save(
        "after_false_color",
        make_rgb_composite(
            red=after.bands["B08"].values,
            green=after.bands["B04"].values,
            blue=after.bands["B03"].values,
            valid=after.valid_mask,
            stretch=fc_stretch,
        ),
        "FALSE COLOR NIR-R-G (AFTER)",
        [after_date],
    )

    intersection_valid = before.valid_mask & after.valid_mask
    _save(
        "valid_pixel_mask",
        valid_mask_image(intersection_valid),
        "VALID PIXEL MASK (BEFORE AND AFTER)",
        [before_date, after_date],
    )

    for name, index_arrays in index_before_after.items():
        before_values, before_valid, after_values, after_valid = index_arrays
        index_stretch = percentile_stretch_range(
            [before_values[before_valid], after_values[after_valid]], low_pct=5, high_pct=95
        )
        limit = max(abs(index_stretch[0]), abs(index_stretch[1]))
        _save(
            f"index_{name.lower()}_before",
            diverging_colormap(before_values, before_valid, vmin=-limit, vmax=limit),
            f"{name} (BEFORE)",
            [before_date],
        )
        _save(
            f"index_{name.lower()}_after",
            diverging_colormap(after_values, after_valid, vmin=-limit, vmax=limit),
            f"{name} (AFTER)",
            [after_date],
        )

        diff_values = after_values - before_values
        diff_valid = intersection_valid & before_valid & after_valid
        if np.any(diff_valid):
            diff_limit = float(np.percentile(np.abs(diff_values[diff_valid]), 95)) or 1e-6
        else:
            diff_limit = 1e-6
        diff_display = np.where(diff_valid, diff_values, np.nan)
        _save(
            f"index_{name.lower()}_difference",
            diverging_colormap(diff_display, diff_valid, vmin=-diff_limit, vmax=diff_limit),
            f"{name} DIFFERENCE (AFTER MINUS BEFORE)",
            [before_date, after_date],
        )

    return paths


def default_sign_fn(href: str, *, settings: Settings, client: httpx.Client) -> tuple[str, str]:
    stable = strip_query(href)
    response = client.get(settings.planetary_computer_sas_sign_url, params={"href": href})
    response.raise_for_status()
    signed = response.json()["href"]
    return signed, stable


def _band_definitions() -> dict[str, Any]:
    return {
        "B02": {"description": "blue", "native_resolution_m": 10, "resample_method": "bilinear"},
        "B03": {"description": "green", "native_resolution_m": 10, "resample_method": "bilinear"},
        "B04": {"description": "red", "native_resolution_m": 10, "resample_method": "bilinear"},
        "B08": {
            "description": "near infrared",
            "native_resolution_m": 10,
            "resample_method": "bilinear",
        },
        "B11": {"description": "SWIR1", "native_resolution_m": 20, "resample_method": "bilinear"},
        "B12": {"description": "SWIR2", "native_resolution_m": 20, "resample_method": "bilinear"},
        "SCL": {
            "description": "scene classification layer",
            "native_resolution_m": 20,
            "resample_method": "nearest",
        },
    }


def _get_or_create_run(
    session: Session,
    *,
    site: MonitoringSite,
    before_scene: SatelliteScene,
    after_scene: SatelliteScene,
    control_scene: SatelliteScene | None,
    grid: AnalysisGrid,
    aoi_label: str,
    processing_parameters: dict[str, Any],
    band_definitions: dict[str, Any],
    result_summary: dict[str, Any],
    total_bytes_read: int,
    status: SpectralComparisonStatus,
    error_message: str | None,
) -> SpectralComparisonRun:
    existing = session.scalar(
        select(SpectralComparisonRun).where(
            SpectralComparisonRun.monitoring_site_id == site.id,
            SpectralComparisonRun.before_scene_id == before_scene.id,
            SpectralComparisonRun.after_scene_id == after_scene.id,
            SpectralComparisonRun.aoi_label == aoi_label,
            SpectralComparisonRun.algorithm_version == ALGORITHM_VERSION,
        )
    )

    aoi_multipolygon = MultiPolygon([grid.aoi_polygon_wgs84])
    fields = dict(
        control_scene_id=control_scene.id if control_scene is not None else None,
        algorithm_name=ALGORITHM_NAME,
        aoi_geometry=from_shape(aoi_multipolygon, srid=4326),
        target_resolution_m=int(grid.resolution_m),
        mask_definition=MASK_DEFINITION,
        band_definitions=band_definitions,
        processing_parameters=processing_parameters,
        status=status,
        result_summary=result_summary,
        bytes_read=total_bytes_read,
        completed_at=datetime.now(UTC),
        error_message=error_message,
    )

    if existing is not None:
        for key, value in fields.items():
            setattr(existing, key, value)
        return existing

    run = SpectralComparisonRun(
        monitoring_site_id=site.id,
        before_scene_id=before_scene.id,
        after_scene_id=after_scene.id,
        aoi_label=aoi_label,
        algorithm_version=ALGORITHM_VERSION,
        **fields,
    )
    session.add(run)
    return run


def run_spectral_comparison(
    session: Session,
    *,
    settings: Settings,
    site: MonitoringSite,
    before_item_id: str,
    after_item_id: str,
    control_item_id: str | None,
    buffer_km: float,
    resolution_m: float,
    dry_run: bool,
    output_dir: Path,
    pc_client: StacClient | None = None,
    sign_fn: SignFn | None = None,
    range_source_factory: RangeSourceFactory | None = None,
) -> SpectralComparisonReport:
    aoi_label = f"{buffer_km}km search AOI around site point (not a facility boundary)"
    scene_repo = SatelliteSceneRepository(session)

    before_scene = scene_repo.get_by_external_item_id(before_item_id)
    after_scene = scene_repo.get_by_external_item_id(after_item_id)
    if before_scene is None:
        raise SpectralComparisonError(
            f"no catalogued Copernicus scene found for {before_item_id!r}"
        )
    if after_scene is None:
        raise SpectralComparisonError(
            f"no catalogued Copernicus scene found for {after_item_id!r}"
        )

    control_scene: SatelliteScene | None = None
    if control_item_id is not None:
        control_scene = scene_repo.get_by_external_item_id(control_item_id)
        if control_scene is None:
            raise SpectralComparisonError(
                f"no catalogued Copernicus scene found for control {control_item_id!r}"
            )
        if control_scene.id in (before_scene.id, after_scene.id):
            raise SpectralComparisonError(
                "the control scene must not be used as the primary before/after comparison"
            )

    if before_scene.relative_orbit != after_scene.relative_orbit:
        raise SpectralComparisonError(
            f"{REQUIRED_RELATIVE_ORBIT_MATCH_MSG} "
            f"(before R{before_scene.relative_orbit}, after R{after_scene.relative_orbit})"
        )

    site_point = to_shape(site.location)
    grid = build_analysis_grid(
        lon=site_point.x, lat=site_point.y, buffer_km=buffer_km, resolution_m=resolution_m
    )
    # The actual circular AOI rasterized onto the square analysis grid --
    # built once, reused identically for both dates, so grid corners (and
    # any other pixel outside the real 5 km circle) are never counted as
    # valid. See docs/spectral-comparison.md "Circular AOI masking".
    aoi_mask = rasterize_aoi_mask(grid)

    resolved_pc_client = pc_client or build_client("planetary_computer", settings)

    timeout = settings.stac_request_timeout_seconds
    owns_sign_client = sign_fn is None
    sign_http_client = httpx.Client(timeout=timeout) if owns_sign_client else None
    resolved_sign_fn: SignFn = sign_fn or (
        lambda href: default_sign_fn(href, settings=settings, client=sign_http_client)
    )

    owns_range_client = range_source_factory is None
    range_http_client = httpx.Client(timeout=timeout) if owns_range_client else None
    resolved_range_source_factory: RangeSourceFactory = range_source_factory or (
        lambda url: HttpRangeSource(range_http_client, url)
    )

    try:
        acquisition_dates = [before_scene.acquisition_datetime, after_scene.acquisition_datetime]
        date_from = min(acquisition_dates).date() - timedelta(days=1)
        date_to = max(acquisition_dates).date() + timedelta(days=1)
        try:
            pc_items = resolved_pc_client.search(
                StacSearchParams(
                    collection="sentinel-2-l2a",
                    aoi_geometry=mapping(grid.aoi_polygon_wgs84),
                    date_from=date_from,
                    date_to=date_to,
                    limit=100,
                )
            )
        except StacProviderError as exc:
            return _failed_report(
                site_slug=site.slug,
                before_item_id=before_item_id,
                after_item_id=after_item_id,
                control_item_id=control_item_id,
                aoi_label=aoi_label,
                resolution_m=resolution_m,
                dry_run=dry_run,
                error_message=f"Planetary Computer search failed: {exc}",
            )

        pc_items_by_id = {item.id: item for item in pc_items}
        match_candidates = [
            MatchCandidate(
                item_id=item.id,
                platform=item.properties.platform or "",
                datetime_=item.properties.datetime,
                mgrs_tile=_extra(item.properties, "s2:mgrs_tile"),
                geometry=item.geometry,
            )
            for item in pc_items
        ]

        try:
            before_result = _read_scene(
                scene=before_scene,
                grid=grid,
                aoi_mask=aoi_mask,
                match_candidates=match_candidates,
                pc_items_by_id=pc_items_by_id,
                sign_fn=resolved_sign_fn,
                range_source_factory=resolved_range_source_factory,
            )
            after_result = _read_scene(
                scene=after_scene,
                grid=grid,
                aoi_mask=aoi_mask,
                match_candidates=match_candidates,
                pc_items_by_id=pc_items_by_id,
                sign_fn=resolved_sign_fn,
                range_source_factory=resolved_range_source_factory,
            )
        except (SpectralComparisonError, UnsupportedTiffError) as exc:
            return _failed_report(
                site_slug=site.slug,
                before_item_id=before_item_id,
                after_item_id=after_item_id,
                control_item_id=control_item_id,
                aoi_label=aoi_label,
                resolution_m=resolution_m,
                dry_run=dry_run,
                error_message=str(exc),
            )

        index_comparisons = _compute_index_comparisons(before=before_result, after=after_result)

        before_indices = compute_indices(
            {name: before_result.bands[name].values for name in REFLECTANCE_BAND_NAMES},
            before_result.valid_mask,
        )
        after_indices = compute_indices(
            {name: after_result.bands[name].values for name in REFLECTANCE_BAND_NAMES},
            after_result.valid_mask,
        )
        index_before_after = {
            name: (
                before_indices[name][0],
                before_indices[name][1],
                after_indices[name][0],
                after_indices[name][1],
            )
            for name in INDEX_FORMULAS
        }

        output_dir.mkdir(parents=True, exist_ok=True)
        preview_paths = _write_previews(
            before=before_result, after=after_result, index_before_after=index_before_after,
            grid=grid, aoi_mask=aoi_mask, output_dir=output_dir,
        )

        total_bytes_read = before_result.total_bytes_read + after_result.total_bytes_read
        bytes_read_by_band = {
            f"before_{name}": before_result.bands[name].bytes_read for name in ALL_BAND_NAMES
        }
        bytes_read_by_band.update(
            {f"after_{name}": after_result.bands[name].bytes_read for name in ALL_BAND_NAMES}
        )

        valid_pixel_stats = {
            # The full square bounding grid -- NOT the AOI. Reported
            # explicitly so a square-grid count is never mistaken for an
            # AOI-restricted count again.
            "square_grid_pixel_count": grid.width * grid.height,
            # The actual 5 km circular search AOI, rasterized onto that
            # square grid via AOI_PIXEL_INCLUSION_RULE -- this is the
            # denominator every statistic below actually uses.
            "circular_aoi_pixel_count": int(np.count_nonzero(aoi_mask)),
            "before_valid_count": int(np.count_nonzero(before_result.valid_mask)),
            "after_valid_count": int(np.count_nonzero(after_result.valid_mask)),
            "intersection_valid_count": int(
                np.count_nonzero(before_result.valid_mask & after_result.valid_mask)
            ),
        }

        processing_parameters = {
            "source_crs": {
                "before": f"EPSG:{grid.epsg}",
                "after": f"EPSG:{grid.epsg}",
            },
            "target_crs": f"EPSG:{grid.epsg}",
            "grid": grid.to_dict(),
            "aoi_pixel_inclusion_rule": AOI_PIXEL_INCLUSION_RULE,
            "reflectance_scaling": {
                "before": {
                    name: {
                        "scale": before_result.bands[name].reflectance_scaling.scale,
                        "offset": before_result.bands[name].reflectance_scaling.offset,
                        "source": before_result.bands[name].reflectance_scaling.source,
                    }
                    for name in REFLECTANCE_BAND_NAMES
                },
                "after": {
                    name: {
                        "scale": after_result.bands[name].reflectance_scaling.scale,
                        "offset": after_result.bands[name].reflectance_scaling.offset,
                        "source": after_result.bands[name].reflectance_scaling.source,
                    }
                    for name in REFLECTANCE_BAND_NAMES
                },
            },
            "nodata_handling": (
                "source nodata (GDAL_NODATA tag if present, else 0.0 -- the documented "
                "Sentinel-2/Planetary Computer convention) is excluded before resampling; "
                "a bilinear output pixel is valid only if all four contributing source "
                "pixels are in-bounds and not nodata"
            ),
            "matched_planetary_computer_items": {
                "before": before_result.matched_item_id,
                "after": after_result.matched_item_id,
            },
            "band_asset_urls": {
                "before": {name: b.stable_asset_url for name, b in before_result.bands.items()},
                "after": {name: b.stable_asset_url for name, b in after_result.bands.items()},
            },
        }

        result_summary = {
            "indices": {ic.name: asdict(ic) for ic in index_comparisons},
            "valid_pixel_stats": valid_pixel_stats,
            "aoi_disclaimer": AOI_DISCLAIMER,
            "no_environmental_conclusion_disclaimer": NO_ENVIRONMENTAL_CONCLUSION_DISCLAIMER,
            "scientific_limitations": SCIENTIFIC_LIMITATIONS,
            # The scenes' own acquisition dates -- distinct from
            # started_at/completed_at, which are this *run's* processing
            # timestamps, not the imagery dates.
            "before_acquisition_datetime": before_scene.acquisition_datetime.isoformat(),
            "after_acquisition_datetime": after_scene.acquisition_datetime.isoformat(),
        }

        status: Status = "completed"
        persisted = False
        run_id: str | None = None
        if not dry_run:
            run = _get_or_create_run(
                session,
                site=site,
                before_scene=before_scene,
                after_scene=after_scene,
                control_scene=control_scene,
                grid=grid,
                aoi_label=aoi_label,
                processing_parameters=processing_parameters,
                band_definitions=_band_definitions(),
                result_summary=result_summary,
                total_bytes_read=total_bytes_read,
                status=SpectralComparisonStatus.COMPLETED,
                error_message=None,
            )
            session.commit()
            persisted = True
            run_id = str(run.id)

        return SpectralComparisonReport(
            site_slug=site.slug,
            before_item_id=before_item_id,
            after_item_id=after_item_id,
            control_item_id=control_item_id,
            algorithm_name=ALGORITHM_NAME,
            algorithm_version=ALGORITHM_VERSION,
            aoi_label=aoi_label,
            target_resolution_m=resolution_m,
            dry_run=dry_run,
            persisted=persisted,
            status=status,
            error_message=None,
            grid=grid.to_dict(),
            mask_definition=MASK_DEFINITION,
            band_definitions=_band_definitions(),
            processing_parameters=processing_parameters,
            total_bytes_read=total_bytes_read,
            bytes_read_by_band=bytes_read_by_band,
            valid_pixel_stats=valid_pixel_stats,
            index_comparisons=[asdict(ic) for ic in index_comparisons],
            preview_paths=preview_paths,
            run_id=run_id,
        )
    finally:
        if owns_sign_client and sign_http_client is not None:
            sign_http_client.close()
        if owns_range_client and range_http_client is not None:
            range_http_client.close()
