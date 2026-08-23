"""Satellite scene discovery orchestration (Milestone 5A).

Builds a search-only AOI around a monitoring site, queries the configured
STAC provider (falling back automatically if it fails), validates the
response, and -- for a real (non-dry-run) invocation -- persists scene
metadata transactionally and idempotently. See docs/satellite-catalog.md.

This module never downloads raster pixels, never performs change
detection, and never derives a risk or safety conclusion -- it only
catalogs what scenes exist and their metadata.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from typing import Any, Literal

from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import MultiPolygon, shape
from shapely.geometry.base import BaseGeometry
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.geometry_utils import build_circular_aoi, distance_meters
from app.models.monitoring_site import MonitoringSite
from app.models.satellite import (
    SatelliteScene,
    SceneDiscoveryRun,
    SceneDiscoveryStatus,
    SiteSceneLink,
    StacProvider,
)
from app.schemas.stac import StacItem
from app.services.stac.base import StacClient, StacProviderError, StacSearchParams
from app.services.stac.factory import build_primary_and_fallback

DiscoveryMode = Literal["dry_run", "real_run"]
DiscoveryStatus = Literal["validated", "completed", "failed"]

AOI_DISCLAIMER = (
    "search_geometry is a SEARCH AOI ONLY: a {buffer_km} km buffer around the "
    "site's registered point, used only to ask the STAC provider which scenes "
    "cover roughly this area. It is NOT the facility boundary, NOT an impact "
    "zone, and NOT a risk zone."
)


@dataclass
class SceneSummary:
    provider: str
    external_item_id: str
    collection: str
    acquisition_datetime: str
    cloud_cover: float | None
    platform: str | None
    constellation: str | None
    asset_names: list[str]
    stored: bool


@dataclass
class DiscoveryReport:
    site_slug: str
    provider_requested: str
    provider_used: str
    fallback_used: bool
    collection: str
    date_from: str
    date_to: str
    buffer_km: float
    cloud_cover_max: float | None
    mode: DiscoveryMode
    status: DiscoveryStatus
    persisted: bool
    items_found: int
    items_stored: int
    scenes: list[SceneSummary]
    aoi_note: str
    discovery_run_id: str | None = None
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _to_multipolygon(geometry: dict[str, Any]) -> BaseGeometry:
    geom = shape(geometry)
    if geom.geom_type == "Polygon":
        return MultiPolygon([geom])
    if geom.geom_type == "MultiPolygon":
        return geom
    raise StacProviderError(
        f"unsupported STAC item geometry type: {geom.geom_type!r} "
        "(expected Polygon or MultiPolygon)"
    )


def _compute_item_checksum(item: StacItem) -> str:
    canonical = json.dumps(item.model_dump(mode="json", by_alias=True), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _extract_source_url(item: StacItem) -> str | None:
    for link in item.links:
        if link.get("rel") == "self" and isinstance(link.get("href"), str):
            return link["href"]
    return None


def _summarize(item: StacItem, *, provider: str, collection: str, stored: bool) -> SceneSummary:
    return SceneSummary(
        provider=provider,
        external_item_id=item.id,
        collection=collection,
        acquisition_datetime=item.properties.datetime.isoformat(),
        cloud_cover=item.properties.eo_cloud_cover,
        platform=item.properties.platform,
        constellation=item.properties.constellation,
        asset_names=sorted(item.assets.keys()),
        stored=stored,
    )


def _get_or_create_scene(
    session: Session,
    *,
    provider: StacProvider,
    collection: str,
    item: StacItem,
) -> tuple[SatelliteScene, bool]:
    existing = session.scalar(
        select(SatelliteScene).where(
            SatelliteScene.provider == provider,
            SatelliteScene.collection == collection,
            SatelliteScene.external_item_id == item.id,
        )
    )
    if existing is not None:
        return existing, False

    geometry = _to_multipolygon(item.geometry)
    scene = SatelliteScene(
        provider=provider,
        collection=collection,
        external_item_id=item.id,
        platform=item.properties.platform,
        constellation=item.properties.constellation,
        acquisition_datetime=item.properties.datetime,
        geometry=from_shape(geometry, srid=4326),
        bbox=list(item.bbox),
        cloud_cover=item.properties.eo_cloud_cover,
        orbit_direction=item.properties.sat_orbit_state,
        relative_orbit=item.properties.sat_relative_orbit,
        processing_level=item.properties.processing_level,
        # Deliberately narrower than the raw STAC asset object: only the
        # URL-shaped/descriptive fields this project actually reads
        # (href/type/title/roles), never provider-specific extras like
        # `file:local_path` or `proj:shape` -- the complete original asset
        # object is still preserved in raw_stac_item for reproducibility.
        asset_metadata={
            name: {
                "href": asset.href,
                "type": asset.type,
                "title": asset.title,
                "roles": asset.roles,
            }
            for name, asset in item.assets.items()
        },
        source_url=_extract_source_url(item),
        raw_stac_item=item.model_dump(mode="json", by_alias=True),
        checksum=_compute_item_checksum(item),
    )
    session.add(scene)
    session.flush()
    return scene, True


def _get_or_create_link(
    session: Session,
    *,
    site: MonitoringSite,
    scene: SatelliteScene,
    aoi_geometry: dict[str, Any],
) -> bool:
    existing = session.scalar(
        select(SiteSceneLink).where(
            SiteSceneLink.monitoring_site_id == site.id,
            SiteSceneLink.satellite_scene_id == scene.id,
        )
    )
    if existing is not None:
        return False

    scene_geometry = to_shape(scene.geometry)
    aoi_shape = shape(aoi_geometry)
    site_point = to_shape(site.location)

    link = SiteSceneLink(
        monitoring_site_id=site.id,
        satellite_scene_id=scene.id,
        intersects_aoi=bool(aoi_shape.intersects(scene_geometry)),
        distance_to_site_m=distance_meters(site_point.x, site_point.y, scene_geometry),
        suitable_for_analysis=None,
        suitability_notes=None,
    )
    session.add(link)
    return True


def _resolve_clients(
    settings: Settings,
    primary_client: StacClient | None,
    fallback_client: StacClient | None,
) -> tuple[StacClient, StacClient]:
    if primary_client is not None and fallback_client is not None:
        return primary_client, fallback_client
    built_primary, built_fallback = build_primary_and_fallback(settings)
    return primary_client or built_primary, fallback_client or built_fallback


def run_discovery(
    session: Session,
    *,
    settings: Settings,
    site: MonitoringSite,
    collection: str,
    date_from: date,
    date_to: date,
    buffer_km: float,
    cloud_cover_max: float | None,
    dry_run: bool,
    limit: int = 100,
    primary_client: StacClient | None = None,
    fallback_client: StacClient | None = None,
) -> DiscoveryReport:
    site_point = to_shape(site.location)
    aoi_geometry = build_circular_aoi(site_point.x, site_point.y, buffer_km)
    aoi_note = AOI_DISCLAIMER.format(buffer_km=buffer_km)

    params = StacSearchParams(
        collection=collection,
        aoi_geometry=aoi_geometry,
        date_from=date_from,
        date_to=date_to,
        cloud_cover_max=cloud_cover_max,
        limit=limit,
    )

    primary, fallback = _resolve_clients(settings, primary_client, fallback_client)
    provider_used = primary.provider_name
    fallback_used = False
    error_message: str | None = None
    items: list[StacItem] = []

    try:
        items = primary.search(params)
    except StacProviderError as primary_exc:
        try:
            items = fallback.search(params)
            provider_used = fallback.provider_name
            fallback_used = True
        except StacProviderError as fallback_exc:
            error_message = (
                f"primary provider ({primary.provider_name}) failed: {primary_exc}; "
                f"fallback provider ({fallback.provider_name}) also failed: {fallback_exc}"
            )

    if error_message is not None:
        discovery_run_id: str | None = None
        if not dry_run:
            run = SceneDiscoveryRun(
                monitoring_site_id=site.id,
                provider=StacProvider(settings.stac_provider),
                collection=collection,
                date_from=date_from,
                date_to=date_to,
                search_geometry=aoi_geometry,
                filters={"cloud_cover_max": cloud_cover_max, "buffer_km": buffer_km},
                status=SceneDiscoveryStatus.FAILED,
                items_found=0,
                items_stored=0,
                error_message=error_message,
                completed_at=datetime.now(UTC),
            )
            session.add(run)
            session.commit()
            discovery_run_id = str(run.id)
        return DiscoveryReport(
            site_slug=site.slug,
            provider_requested=settings.stac_provider,
            provider_used=provider_used,
            fallback_used=fallback_used,
            collection=collection,
            date_from=date_from.isoformat(),
            date_to=date_to.isoformat(),
            buffer_km=buffer_km,
            cloud_cover_max=cloud_cover_max,
            mode="dry_run" if dry_run else "real_run",
            status="failed",
            persisted=not dry_run,
            items_found=0,
            items_stored=0,
            scenes=[],
            aoi_note=aoi_note,
            discovery_run_id=discovery_run_id,
            error_message=error_message,
        )

    if dry_run:
        # A successful dry run queries the provider and reports what it
        # found, but writes nothing: no scene_discovery_runs row, no
        # satellite_scenes rows, no site_scene_links rows.
        return DiscoveryReport(
            site_slug=site.slug,
            provider_requested=settings.stac_provider,
            provider_used=provider_used,
            fallback_used=fallback_used,
            collection=collection,
            date_from=date_from.isoformat(),
            date_to=date_to.isoformat(),
            buffer_km=buffer_km,
            cloud_cover_max=cloud_cover_max,
            mode="dry_run",
            status="validated",
            persisted=False,
            items_found=len(items),
            items_stored=0,
            scenes=[
                _summarize(item, provider=provider_used, collection=collection, stored=False)
                for item in items
            ],
            aoi_note=aoi_note,
        )

    # Real ingestion: one transaction for the run row and every scene/link
    # it produces -- all committed together, or (on any failure) none of it
    # is, exactly like app/services/site_import.py's run_import.
    try:
        run = SceneDiscoveryRun(
            monitoring_site_id=site.id,
            provider=StacProvider(provider_used),
            collection=collection,
            date_from=date_from,
            date_to=date_to,
            search_geometry=aoi_geometry,
            filters={"cloud_cover_max": cloud_cover_max, "buffer_km": buffer_km},
            status=SceneDiscoveryStatus.RUNNING,
            items_found=len(items),
        )
        session.add(run)
        session.flush()

        summaries: list[SceneSummary] = []
        items_stored = 0
        for item in items:
            scene, created = _get_or_create_scene(
                session, provider=StacProvider(provider_used), collection=collection, item=item
            )
            _get_or_create_link(session, site=site, scene=scene, aoi_geometry=aoi_geometry)
            if created:
                items_stored += 1
            summaries.append(
                _summarize(item, provider=provider_used, collection=collection, stored=created)
            )

        run.status = SceneDiscoveryStatus.COMPLETED
        run.items_stored = items_stored
        run.completed_at = datetime.now(UTC)
        session.commit()
    except Exception:
        session.rollback()
        raise

    return DiscoveryReport(
        site_slug=site.slug,
        provider_requested=settings.stac_provider,
        provider_used=provider_used,
        fallback_used=fallback_used,
        collection=collection,
        date_from=date_from.isoformat(),
        date_to=date_to.isoformat(),
        buffer_km=buffer_km,
        cloud_cover_max=cloud_cover_max,
        mode="real_run",
        status="completed",
        persisted=True,
        items_found=len(items),
        items_stored=items_stored,
        scenes=summaries,
        aoi_note=aoi_note,
        discovery_run_id=str(run.id),
    )
