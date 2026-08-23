import enum
import uuid
from typing import Any

from app.models.satellite import SatelliteScene, SceneDiscoveryRun, SiteSceneLink
from app.schemas.satellite import (
    SatelliteSceneList,
    SatelliteSceneRead,
    SceneDiscoveryRunList,
    SceneDiscoveryRunRead,
)


def _enum_value(value: Any) -> Any:
    return value.value if isinstance(value, enum.Enum) else value


def to_scene_read(scene: SatelliteScene, link: SiteSceneLink | None = None) -> SatelliteSceneRead:
    return SatelliteSceneRead(
        id=scene.id,
        provider=_enum_value(scene.provider),
        collection=scene.collection,
        external_item_id=scene.external_item_id,
        platform=scene.platform,
        constellation=scene.constellation,
        acquisition_datetime=scene.acquisition_datetime,
        bbox=list(scene.bbox),
        cloud_cover=scene.cloud_cover,
        orbit_direction=scene.orbit_direction,
        relative_orbit=scene.relative_orbit,
        processing_level=scene.processing_level,
        asset_names=sorted(scene.asset_metadata.keys()),
        source_url=scene.source_url,
        discovered_at=scene.discovered_at,
        checksum=scene.checksum,
        suitable_for_analysis=link.suitable_for_analysis if link is not None else None,
    )


def to_scene_list(
    site_id: uuid.UUID,
    scenes: list[tuple[SatelliteScene, SiteSceneLink]],
    *,
    total: int,
    limit: int,
    offset: int,
) -> SatelliteSceneList:
    return SatelliteSceneList(
        monitoring_site_id=site_id,
        total=total,
        limit=limit,
        offset=offset,
        scenes=[to_scene_read(scene, link) for scene, link in scenes],
    )


def to_discovery_run_read(run: SceneDiscoveryRun) -> SceneDiscoveryRunRead:
    return SceneDiscoveryRunRead(
        id=run.id,
        monitoring_site_id=run.monitoring_site_id,
        provider=_enum_value(run.provider),
        collection=run.collection,
        date_from=run.date_from,
        date_to=run.date_to,
        search_geometry=run.search_geometry,
        filters=run.filters,
        status=_enum_value(run.status),
        items_found=run.items_found,
        items_stored=run.items_stored,
        error_message=run.error_message,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


def to_discovery_run_list(
    site_id: uuid.UUID,
    runs: list[SceneDiscoveryRun],
    *,
    total: int,
    limit: int,
    offset: int,
) -> SceneDiscoveryRunList:
    return SceneDiscoveryRunList(
        monitoring_site_id=site_id,
        total=total,
        limit=limit,
        offset=offset,
        runs=[to_discovery_run_read(run) for run in runs],
    )
