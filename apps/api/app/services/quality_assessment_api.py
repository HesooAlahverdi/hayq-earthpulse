import enum
import uuid
from datetime import datetime
from typing import Any

from app.models.quality_assessment import SceneQualityAssessment
from app.schemas.quality_assessment import (
    SceneQualityAssessmentList,
    SceneQualityAssessmentRead,
    SceneQualitySummary,
)


def _enum_value(value: Any) -> Any:
    return value.value if isinstance(value, enum.Enum) else value


def to_assessment_read(assessment: SceneQualityAssessment) -> SceneQualityAssessmentRead:
    return SceneQualityAssessmentRead(
        id=assessment.id,
        monitoring_site_id=assessment.monitoring_site_id,
        satellite_scene_id=assessment.satellite_scene_id,
        assessment_type=assessment.assessment_type,
        algorithm_name=assessment.algorithm_name,
        algorithm_version=assessment.algorithm_version,
        aoi_label=assessment.aoi_label,
        source_provider=assessment.source_provider,
        matched_provider_item_id=assessment.matched_provider_item_id,
        match_method=assessment.match_method,
        match_confidence=assessment.match_confidence,
        scl_asset_url=assessment.scl_asset_url,
        total_pixels=assessment.total_pixels,
        valid_pixels=assessment.valid_pixels,
        class_counts=assessment.class_counts,
        no_data_fraction=assessment.no_data_fraction,
        cloud_shadow_fraction=assessment.cloud_shadow_fraction,
        medium_cloud_fraction=assessment.medium_cloud_fraction,
        high_cloud_fraction=assessment.high_cloud_fraction,
        cirrus_fraction=assessment.cirrus_fraction,
        snow_ice_fraction=assessment.snow_ice_fraction,
        combined_obstructed_fraction=assessment.combined_obstructed_fraction,
        clear_observation_fraction=assessment.clear_observation_fraction,
        bytes_read=assessment.bytes_read,
        status=_enum_value(assessment.status),
        error_message=assessment.error_message,
        assessed_at=assessment.assessed_at,
    )


def to_assessment_list(
    scene_id: uuid.UUID, assessments: list[SceneQualityAssessment]
) -> SceneQualityAssessmentList:
    return SceneQualityAssessmentList(
        satellite_scene_id=scene_id,
        assessments=[to_assessment_read(a) for a in assessments],
    )


def _rank_key(read: SceneQualityAssessmentRead) -> float:
    return read.clear_observation_fraction if read.clear_observation_fraction is not None else -1.0


def to_summary(
    site_id: uuid.UUID,
    assessments: list[SceneQualityAssessment],
    *,
    total_catalogued_scenes: int,
    technically_suitable_count: int,
    latest_assessed_acquisition: datetime | None,
) -> SceneQualitySummary:
    reads = [to_assessment_read(a) for a in assessments]
    completed = [r for r in reads if r.status == "completed"]
    ranked = sorted(completed, key=_rank_key, reverse=True)
    best = ranked[0] if ranked else None
    assessed_count = len(reads)
    return SceneQualitySummary(
        monitoring_site_id=site_id,
        aoi_label=reads[0].aoi_label if reads else None,
        total_catalogued_scenes=total_catalogued_scenes,
        assessed_scene_count=assessed_count,
        technically_suitable_count=technically_suitable_count,
        unassessed_scene_count=max(0, total_catalogued_scenes - assessed_count),
        failed_count=assessed_count - len(completed),
        latest_assessed_acquisition=latest_assessed_acquisition,
        best_scene_id=best.satellite_scene_id if best else None,
        best_clear_observation_fraction=best.clear_observation_fraction if best else None,
        assessments=reads,
    )
