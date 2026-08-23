import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import (
    get_monitoring_site_repository,
    get_quality_assessment_repository,
    get_satellite_scene_repository,
)
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.repositories.quality_assessment import QualityAssessmentRepository
from app.repositories.satellite import SatelliteSceneRepository
from app.schemas.quality_assessment import SceneQualityAssessmentList, SceneQualitySummary
from app.services.quality_assessment_api import to_assessment_list, to_summary

router = APIRouter(tags=["quality-assessments"])


@router.get("/v1/scenes/{scene_id}/quality-assessments", response_model=SceneQualityAssessmentList)
def list_scene_quality_assessments(
    scene_id: uuid.UUID,
    scene_repository: SatelliteSceneRepository = Depends(get_satellite_scene_repository),
    quality_repository: QualityAssessmentRepository = Depends(get_quality_assessment_repository),
) -> SceneQualityAssessmentList:
    if scene_repository.get_by_id(scene_id) is None:
        raise HTTPException(status_code=404, detail="Satellite scene not found")
    return to_assessment_list(scene_id, quality_repository.list_for_scene(scene_id))


@router.get("/v1/sites/{site_id}/scene-quality-summary", response_model=SceneQualitySummary)
def get_site_scene_quality_summary(
    site_id: uuid.UUID,
    site_repository: MonitoringSiteRepository = Depends(get_monitoring_site_repository),
    quality_repository: QualityAssessmentRepository = Depends(get_quality_assessment_repository),
) -> SceneQualitySummary:
    if site_repository.get_by_id(site_id) is None:
        raise HTTPException(status_code=404, detail="Monitoring site not found")
    return to_summary(
        site_id,
        quality_repository.list_for_site(site_id),
        total_catalogued_scenes=quality_repository.count_total_scene_links(site_id),
        technically_suitable_count=quality_repository.count_suitable_links(site_id),
        latest_assessed_acquisition=quality_repository.get_latest_assessed_acquisition(site_id),
    )
