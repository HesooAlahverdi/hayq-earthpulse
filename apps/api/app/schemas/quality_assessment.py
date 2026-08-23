import uuid
from datetime import datetime

from pydantic import BaseModel


class SceneQualityAssessmentRead(BaseModel):
    id: uuid.UUID
    monitoring_site_id: uuid.UUID
    satellite_scene_id: uuid.UUID
    assessment_type: str
    algorithm_name: str
    algorithm_version: str
    aoi_label: str
    source_provider: str
    matched_provider_item_id: str | None
    match_method: str
    match_confidence: str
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
    status: str
    error_message: str | None
    assessed_at: datetime


class SceneQualityAssessmentList(BaseModel):
    satellite_scene_id: uuid.UUID
    assessments: list[SceneQualityAssessmentRead]


class SceneQualitySummary(BaseModel):
    monitoring_site_id: uuid.UUID
    # Restates that the underlying AOI is search-only (not a facility
    # boundary/impact zone/risk zone); null only if nothing has been
    # assessed yet.
    aoi_label: str | None
    total_catalogued_scenes: int
    assessed_scene_count: int
    technically_suitable_count: int
    unassessed_scene_count: int
    failed_count: int
    latest_assessed_acquisition: datetime | None
    best_scene_id: uuid.UUID | None
    best_clear_observation_fraction: float | None
    assessments: list[SceneQualityAssessmentRead]
