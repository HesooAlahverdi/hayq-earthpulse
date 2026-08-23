import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.quality_assessment import SceneQualityAssessment
from app.models.satellite import SatelliteScene, SiteSceneLink


class QualityAssessmentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_scene(self, scene_id: uuid.UUID) -> list[SceneQualityAssessment]:
        stmt = (
            select(SceneQualityAssessment)
            .where(SceneQualityAssessment.satellite_scene_id == scene_id)
            .order_by(SceneQualityAssessment.assessed_at.desc())
        )
        return list(self.session.scalars(stmt))

    def list_for_site(self, site_id: uuid.UUID) -> list[SceneQualityAssessment]:
        stmt = (
            select(SceneQualityAssessment)
            .where(SceneQualityAssessment.monitoring_site_id == site_id)
            .order_by(SceneQualityAssessment.assessed_at.desc())
        )
        return list(self.session.scalars(stmt))

    def count_total_scene_links(self, site_id: uuid.UUID) -> int:
        return (
            self.session.scalar(
                select(func.count(SiteSceneLink.id)).where(
                    SiteSceneLink.monitoring_site_id == site_id
                )
            )
            or 0
        )

    def count_suitable_links(self, site_id: uuid.UUID) -> int:
        return (
            self.session.scalar(
                select(func.count(SiteSceneLink.id)).where(
                    SiteSceneLink.monitoring_site_id == site_id,
                    SiteSceneLink.suitable_for_analysis.is_(True),
                )
            )
            or 0
        )

    def get_latest_assessed_acquisition(self, site_id: uuid.UUID) -> datetime | None:
        stmt = (
            select(func.max(SatelliteScene.acquisition_datetime))
            .select_from(SceneQualityAssessment)
            .join(SatelliteScene, SatelliteScene.id == SceneQualityAssessment.satellite_scene_id)
            .where(SceneQualityAssessment.monitoring_site_id == site_id)
        )
        return self.session.scalar(stmt)
