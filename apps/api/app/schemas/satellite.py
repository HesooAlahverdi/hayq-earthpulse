import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel


class SatelliteSceneRead(BaseModel):
    id: uuid.UUID
    provider: str
    collection: str
    external_item_id: str
    platform: str | None
    constellation: str | None
    acquisition_datetime: datetime
    bbox: list[float]
    cloud_cover: float | None
    orbit_direction: str | None
    relative_orbit: int | None
    processing_level: str | None
    asset_names: list[str]
    source_url: str | None
    discovered_at: datetime
    checksum: str
    # From the site-specific site_scene_links row (null when the scene was
    # fetched outside a site context, e.g. GET /v1/scenes/{id}). Always null
    # in this milestone -- no scene is ever auto-marked suitable; see
    # docs/satellite-catalog.md.
    suitable_for_analysis: bool | None = None


class SatelliteSceneList(BaseModel):
    monitoring_site_id: uuid.UUID
    total: int
    limit: int
    offset: int
    scenes: list[SatelliteSceneRead]


class SceneDiscoveryRunRead(BaseModel):
    id: uuid.UUID
    monitoring_site_id: uuid.UUID
    provider: str
    collection: str
    date_from: date
    date_to: date
    search_geometry: dict[str, Any]
    filters: dict[str, Any]
    status: str
    items_found: int
    items_stored: int
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None
    aoi_note: str = (
        "search_geometry is a search AOI only -- not a facility boundary, "
        "impact zone, or risk zone."
    )


class SceneDiscoveryRunList(BaseModel):
    monitoring_site_id: uuid.UUID
    total: int
    limit: int
    offset: int
    runs: list[SceneDiscoveryRunRead]
