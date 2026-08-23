"""Scene quality assessment orchestration (Milestone 5B-1).

For each candidate Copernicus Sentinel-2 scene already catalogued by
Milestone 5A, this module: (1) matches it to a Microsoft Planetary
Computer STAC item covering the same acquisition, (2) reads only the
minimum raster window of that item's SCL asset covering the site's search
AOI via HTTP range requests, and (3) computes AOI-specific SCL class
statistics. It performs quality assessment only -- no environmental
change, NDVI, pollution, tailings-movement, or risk/safety conclusion is
ever computed or implied here. See docs/scene-quality-assessment.md.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Literal

import httpx
import numpy as np
from geoalchemy2.shape import from_shape, to_shape
from pyproj import Transformer
from shapely import contains_xy
from shapely import ops as shapely_ops
from shapely.geometry import shape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.geometry_utils import build_circular_aoi
from app.models.monitoring_site import MonitoringSite
from app.models.quality_assessment import QualityAssessmentStatus, SceneQualityAssessment
from app.models.satellite import SatelliteScene, SiteSceneLink
from app.schemas.stac import StacItem
from app.services.quality.matching import (
    MatchCandidate,
    extract_mgrs_tile,
    match_scene_to_candidates,
)
from app.services.quality.scl_stats import compute_scl_stats
from app.services.quality.suitability import is_candidate_suitable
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
from app.services.stac.base import StacClient, StacProviderError, StacSearchParams
from app.services.stac.factory import build_client

ALGORITHM_NAME = "Sen2Cor Scene Classification (SCL)"
ASSESSMENT_TYPE = "sentinel2_scl_aoi_cloud_obstruction"

AOI_DISCLAIMER = (
    "aoi_geometry is a SEARCH AOI ONLY: a {buffer_km} km buffer around the "
    "site's registered point. It is NOT the facility boundary, NOT an impact "
    "zone, and NOT a risk zone. This assessment screens scene usability "
    "(cloud/shadow/snow obstruction) only -- it computes no environmental "
    "change, NDVI, pollution, tailings-movement, or risk/safety conclusion."
)

SignFn = Callable[[str], tuple[str, str]]
RangeSourceFactory = Callable[[str], RangeSource]

Status = Literal["completed", "failed"]


@dataclass
class CandidateAssessment:
    scene_id: str
    external_item_id: str
    provider_scene_cloud_cover: float | None
    acquisition_datetime: str
    matched_provider_item_id: str | None
    match_method: str
    match_confidence: str
    algorithm_name: str
    algorithm_version: str
    scl_asset_url: str | None
    total_pixels: int | None
    valid_pixels: int | None
    class_counts: dict[str, int]
    no_data_fraction: float | None
    cloud_shadow_fraction: float | None
    medium_cloud_fraction: float | None
    high_cloud_fraction: float | None
    cirrus_fraction: float | None
    snow_ice_fraction: float | None
    combined_obstructed_fraction: float | None
    clear_observation_fraction: float | None
    bytes_read: int
    status: Status
    error_message: str | None
    # True only when the raster's own embedded CRS (if present) was
    # cross-checked against the STAC item's proj:epsg and matched. Feeds
    # the suitability screening rule (app/services/quality/suitability.py)
    # -- never asserted for a failed match/read.
    crs_valid: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _empty_counts() -> dict[str, int]:
    return {str(c): 0 for c in range(12)}


def _failed(
    scene: SatelliteScene,
    *,
    match_method: str = "acquisition_datetime+mgrs_tile+platform+spatial_intersection",
    match_confidence: str = "none",
    matched_provider_item_id: str | None = None,
    algorithm_version: str = "unknown",
    scl_asset_url: str | None = None,
    bytes_read: int = 0,
    error_message: str,
) -> CandidateAssessment:
    return CandidateAssessment(
        scene_id=str(scene.id),
        external_item_id=scene.external_item_id,
        provider_scene_cloud_cover=scene.cloud_cover,
        acquisition_datetime=scene.acquisition_datetime.isoformat(),
        matched_provider_item_id=matched_provider_item_id,
        match_method=match_method,
        match_confidence=match_confidence,
        algorithm_name=ALGORITHM_NAME,
        algorithm_version=algorithm_version,
        scl_asset_url=scl_asset_url,
        total_pixels=None,
        valid_pixels=None,
        class_counts=_empty_counts(),
        no_data_fraction=None,
        cloud_shadow_fraction=None,
        medium_cloud_fraction=None,
        high_cloud_fraction=None,
        cirrus_fraction=None,
        snow_ice_fraction=None,
        combined_obstructed_fraction=None,
        clear_observation_fraction=None,
        bytes_read=bytes_read,
        status="failed",
        error_message=error_message,
    )


def _extra(properties: Any, key: str) -> Any:
    return (properties.model_extra or {}).get(key)


def assess_scene(
    *,
    scene: SatelliteScene,
    aoi_geometry_wgs84: dict[str, Any],
    pc_items_by_id: dict[str, StacItem],
    match_candidates: list[MatchCandidate],
    sign_fn: SignFn,
    range_source_factory: RangeSourceFactory,
) -> CandidateAssessment:
    mgrs_tile = extract_mgrs_tile(scene.external_item_id)
    aoi_polygon = shape(aoi_geometry_wgs84)

    match = match_scene_to_candidates(
        copernicus_mgrs_tile=mgrs_tile,
        copernicus_platform=scene.platform or "",
        copernicus_datetime=scene.acquisition_datetime,
        aoi_polygon_wgs84=aoi_polygon,
        candidates=match_candidates,
    )

    if match.confidence != "unambiguous" or match.matched_item_id is None:
        return _failed(
            scene,
            match_method=match.method,
            match_confidence=match.confidence,
            error_message=match.reason or "no unambiguous Planetary Computer match",
        )

    matched_item = pc_items_by_id[match.matched_item_id]
    processing_baseline = _extra(matched_item.properties, "s2:processing_baseline") or "unknown"

    scl_asset = matched_item.assets.get("SCL")
    if scl_asset is None:
        return _failed(
            scene,
            match_method=match.method,
            match_confidence=match.confidence,
            matched_provider_item_id=matched_item.id,
            algorithm_version=processing_baseline,
            error_message="matched Planetary Computer item has no 'SCL' asset",
        )

    stable_href = strip_query(scl_asset.href)

    # The projection extension's proj:epsg/proj:transform may be declared
    # per-asset (common for Sentinel-2, where bands have different
    # resolutions/grids) or at the item level (a shared default). Prefer
    # the asset-level value when present -- it describes the exact file
    # being read -- falling back to the item level otherwise.
    asset_extra = scl_asset.model_extra or {}
    proj_epsg = asset_extra.get("proj:epsg") or _extra(matched_item.properties, "proj:epsg")
    proj_transform = asset_extra.get("proj:transform") or _extra(
        matched_item.properties, "proj:transform"
    )

    if not proj_epsg or not proj_transform or len(proj_transform) < 6:
        return _failed(
            scene,
            match_method=match.method,
            match_confidence=match.confidence,
            matched_provider_item_id=matched_item.id,
            algorithm_version=processing_baseline,
            scl_asset_url=stable_href,
            error_message=(
                "matched item is missing proj:epsg/proj:transform metadata; cannot validate CRS"
            ),
        )

    source: RangeSource | None = None
    try:
        signed_href, _ = sign_fn(scl_asset.href)
        source = range_source_factory(signed_href)
        ifd = parse_tiff_ifd(source)

        if ifd.epsg is not None and ifd.epsg != proj_epsg:
            raise UnsupportedTiffError(
                f"raster CRS EPSG:{ifd.epsg} does not match STAC proj:epsg:{proj_epsg}"
            )

        transform = AffineTransform(*[float(v) for v in proj_transform[:6]])

        to_raster_crs = Transformer.from_crs("EPSG:4326", f"EPSG:{proj_epsg}", always_xy=True)
        minx, miny, maxx, maxy = aoi_polygon.bounds
        corner_xs, corner_ys = to_raster_crs.transform(
            [minx, maxx, minx, maxx], [miny, miny, maxy, maxy]
        )
        raster_minx, raster_maxx = min(corner_xs), max(corner_xs)
        raster_miny, raster_maxy = min(corner_ys), max(corner_ys)

        row_start, row_end, col_start, col_end = compute_pixel_window(
            transform, ifd.width, ifd.height, raster_minx, raster_miny, raster_maxx, raster_maxy
        )
        window_array = read_window(source, ifd, row_start, row_end, col_start, col_end)

        cols = np.arange(col_start, col_end) + 0.5
        rows = np.arange(row_start, row_end) + 0.5
        xs = transform.c + cols * transform.a
        ys = transform.f + rows * transform.e
        xx, yy = np.meshgrid(xs, ys)

        aoi_in_raster_crs = shapely_ops.transform(to_raster_crs.transform, aoi_polygon)
        aoi_mask = contains_xy(aoi_in_raster_crs, xx, yy)

        stats = compute_scl_stats(window_array, aoi_mask)
    except UnsupportedTiffError as exc:
        bytes_read = source.bytes_read if source is not None else 0
        return _failed(
            scene,
            match_method=match.method,
            match_confidence=match.confidence,
            matched_provider_item_id=matched_item.id,
            algorithm_version=processing_baseline,
            scl_asset_url=stable_href,
            bytes_read=bytes_read,
            error_message=str(exc),
        )

    return CandidateAssessment(
        scene_id=str(scene.id),
        external_item_id=scene.external_item_id,
        provider_scene_cloud_cover=scene.cloud_cover,
        acquisition_datetime=scene.acquisition_datetime.isoformat(),
        matched_provider_item_id=matched_item.id,
        match_method=match.method,
        match_confidence=match.confidence,
        algorithm_name=ALGORITHM_NAME,
        algorithm_version=processing_baseline,
        scl_asset_url=stable_href,
        total_pixels=stats.total_pixels,
        valid_pixels=stats.valid_pixels,
        class_counts=stats.class_counts,
        no_data_fraction=stats.no_data_fraction,
        cloud_shadow_fraction=stats.cloud_shadow_fraction,
        medium_cloud_fraction=stats.medium_cloud_fraction,
        high_cloud_fraction=stats.high_cloud_fraction,
        cirrus_fraction=stats.cirrus_fraction,
        snow_ice_fraction=stats.snow_ice_fraction,
        combined_obstructed_fraction=stats.combined_obstructed_fraction,
        clear_observation_fraction=stats.clear_observation_fraction,
        bytes_read=source.bytes_read,
        status="completed",
        error_message=None,
        crs_valid=(ifd.epsg == proj_epsg),
    )


@dataclass
class QualityAssessmentReport:
    site_slug: str
    buffer_km: float
    date_from: str
    date_to: str
    dry_run: bool
    persisted: bool
    aoi_note: str
    candidates_considered: int
    candidates_assessed: list[CandidateAssessment] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        return payload


def default_sign_fn(href: str, *, settings: Settings, client: httpx.Client) -> tuple[str, str]:
    stable = strip_query(href)
    response = client.get(settings.planetary_computer_sas_sign_url, params={"href": href})
    response.raise_for_status()
    signed = response.json()["href"]
    return signed, stable


def _get_or_create_assessment(
    session: Session,
    *,
    site: MonitoringSite,
    scene: SatelliteScene,
    aoi_geometry_wgs84: dict[str, Any],
    aoi_label: str,
    result: CandidateAssessment,
) -> SceneQualityAssessment:
    existing = session.scalar(
        select(SceneQualityAssessment).where(
            SceneQualityAssessment.satellite_scene_id == scene.id,
            SceneQualityAssessment.monitoring_site_id == site.id,
            SceneQualityAssessment.aoi_label == aoi_label,
            SceneQualityAssessment.algorithm_version == result.algorithm_version,
        )
    )
    aoi_shape = shape(aoi_geometry_wgs84)
    if aoi_shape.geom_type == "Polygon":
        from shapely.geometry import MultiPolygon

        aoi_shape = MultiPolygon([aoi_shape])

    fields = dict(
        assessment_type=ASSESSMENT_TYPE,
        algorithm_name=result.algorithm_name,
        algorithm_version=result.algorithm_version,
        aoi_geometry=from_shape(aoi_shape, srid=4326),
        aoi_label=aoi_label,
        source_provider="planetary_computer",
        matched_provider_item_id=result.matched_provider_item_id,
        match_method=result.match_method,
        match_confidence=result.match_confidence,
        scl_asset_url=result.scl_asset_url,
        total_pixels=result.total_pixels,
        valid_pixels=result.valid_pixels,
        class_counts=result.class_counts,
        no_data_fraction=result.no_data_fraction,
        cloud_shadow_fraction=result.cloud_shadow_fraction,
        medium_cloud_fraction=result.medium_cloud_fraction,
        high_cloud_fraction=result.high_cloud_fraction,
        cirrus_fraction=result.cirrus_fraction,
        snow_ice_fraction=result.snow_ice_fraction,
        combined_obstructed_fraction=result.combined_obstructed_fraction,
        clear_observation_fraction=result.clear_observation_fraction,
        bytes_read=result.bytes_read,
        status=QualityAssessmentStatus(result.status),
        error_message=result.error_message,
        assessed_at=datetime.now(UTC),
    )

    if existing is not None:
        for key, value in fields.items():
            setattr(existing, key, value)
        return existing

    assessment = SceneQualityAssessment(
        monitoring_site_id=site.id,
        satellite_scene_id=scene.id,
        **fields,
    )
    session.add(assessment)
    return assessment


def _apply_suitability_screening(
    session: Session,
    *,
    site: MonitoringSite,
    scene: SatelliteScene,
    result: CandidateAssessment,
) -> bool | None:
    """Applies the conservative technical screening rule
    (app/services/quality/suitability.py) to a completed assessment and
    updates the corresponding `site_scene_links.suitable_for_analysis`.

    "Suitable" means only "technically suitable for optical analysis under
    the current screening rules" -- never environmentally safe, low risk,
    verified, or normal. A scene that was never assessed keeps
    `suitable_for_analysis` at its default `null`; this function only ever
    touches the link for a scene that was actually assessed in this run.
    """
    if result.status != "completed":
        return None

    total = result.total_pixels or 0
    valid_pixel_fraction = (result.valid_pixels or 0) / total if total > 0 else 0.0

    suitable = is_candidate_suitable(
        unambiguous_match=result.match_confidence == "unambiguous",
        crs_valid=result.crs_valid,
        valid_pixel_fraction=valid_pixel_fraction,
        combined_obstructed_fraction=result.combined_obstructed_fraction or 0.0,
        no_data_fraction=result.no_data_fraction or 0.0,
    )

    link = session.scalar(
        select(SiteSceneLink).where(
            SiteSceneLink.monitoring_site_id == site.id,
            SiteSceneLink.satellite_scene_id == scene.id,
        )
    )
    if link is not None:
        link.suitable_for_analysis = suitable
    return suitable


def run_quality_assessment(
    session: Session,
    *,
    settings: Settings,
    site: MonitoringSite,
    date_from: date,
    date_to: date,
    buffer_km: float,
    dry_run: bool,
    top_n: int = 3,
    pc_client: StacClient | None = None,
    sign_fn: SignFn | None = None,
    range_source_factory: RangeSourceFactory | None = None,
) -> QualityAssessmentReport:
    site_point = to_shape(site.location)
    aoi_geometry = build_circular_aoi(site_point.x, site_point.y, buffer_km)
    aoi_label = f"{buffer_km}km search AOI around site point (not a facility boundary)"

    candidate_stmt = (
        select(SatelliteScene)
        .join(SiteSceneLink, SiteSceneLink.satellite_scene_id == SatelliteScene.id)
        .where(
            SiteSceneLink.monitoring_site_id == site.id,
            SatelliteScene.acquisition_datetime >= date_from,
            SatelliteScene.acquisition_datetime <= date_to,
        )
        .order_by(SatelliteScene.cloud_cover.asc().nulls_last())
    )
    all_candidates = list(session.scalars(candidate_stmt))
    selected = all_candidates[:top_n]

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
        pc_items = resolved_pc_client.search(
            StacSearchParams(
                collection="sentinel-2-l2a",
                aoi_geometry=aoi_geometry,
                date_from=date_from,
                date_to=date_to,
                limit=100,
            )
        )
        pc_search_error: str | None = None
    except StacProviderError as exc:
        pc_items = []
        pc_search_error = str(exc)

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

    assessments: list[CandidateAssessment] = []
    try:
        for scene in selected:
            if pc_search_error is not None:
                assessments.append(
                    _failed(
                        scene,
                        error_message=f"Planetary Computer search failed: {pc_search_error}",
                    )
                )
                continue
            assessments.append(
                assess_scene(
                    scene=scene,
                    aoi_geometry_wgs84=aoi_geometry,
                    pc_items_by_id=pc_items_by_id,
                    match_candidates=match_candidates,
                    sign_fn=resolved_sign_fn,
                    range_source_factory=resolved_range_source_factory,
                )
            )
    finally:
        if owns_sign_client and sign_http_client is not None:
            sign_http_client.close()
        if owns_range_client and range_http_client is not None:
            range_http_client.close()

    completed = [a for a in assessments if a.status == "completed"]
    failed = [a for a in assessments if a.status != "completed"]

    def _rank_key(assessment: CandidateAssessment) -> float:
        return (
            assessment.clear_observation_fraction
            if assessment.clear_observation_fraction is not None
            else -1.0
        )

    completed.sort(key=_rank_key, reverse=True)
    ranked = completed + failed

    persisted = False
    if not dry_run:
        for scene, result in zip(selected, assessments, strict=True):
            _get_or_create_assessment(
                session,
                site=site,
                scene=scene,
                aoi_geometry_wgs84=aoi_geometry,
                aoi_label=aoi_label,
                result=result,
            )
            _apply_suitability_screening(session, site=site, scene=scene, result=result)
        session.commit()
        persisted = True

    return QualityAssessmentReport(
        site_slug=site.slug,
        buffer_km=buffer_km,
        date_from=date_from.isoformat(),
        date_to=date_to.isoformat(),
        dry_run=dry_run,
        persisted=persisted,
        aoi_note=AOI_DISCLAIMER.format(buffer_km=buffer_km),
        candidates_considered=len(all_candidates),
        candidates_assessed=ranked,
    )
