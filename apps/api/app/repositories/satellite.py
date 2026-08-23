import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.satellite import SatelliteScene, SceneDiscoveryRun, SiteSceneLink, StacProvider


class SatelliteSceneRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, scene_id: uuid.UUID) -> SatelliteScene | None:
        return self.session.get(SatelliteScene, scene_id)

    def get_by_external_item_id(
        self, external_item_id: str, *, provider: StacProvider = StacProvider.COPERNICUS
    ) -> SatelliteScene | None:
        return self.session.scalar(
            select(SatelliteScene).where(
                SatelliteScene.provider == provider,
                SatelliteScene.external_item_id == external_item_id,
            )
        )

    def list_for_site(
        self,
        site_id: uuid.UUID,
        *,
        collection: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        cloud_cover_max: float | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[tuple[SatelliteScene, SiteSceneLink]], int]:
        conditions = [SiteSceneLink.monitoring_site_id == site_id]
        if collection is not None:
            conditions.append(SatelliteScene.collection == collection)
        if date_from is not None:
            conditions.append(SatelliteScene.acquisition_datetime >= date_from)
        if date_to is not None:
            conditions.append(SatelliteScene.acquisition_datetime <= date_to)
        if cloud_cover_max is not None:
            conditions.append(SatelliteScene.cloud_cover <= cloud_cover_max)

        # Joined with the site-specific link (not just the scene) so the
        # per-site suitable_for_analysis judgment -- always null in this
        # milestone -- can be surfaced honestly rather than assumed.
        base = (
            select(SatelliteScene, SiteSceneLink)
            .join(SiteSceneLink, SiteSceneLink.satellite_scene_id == SatelliteScene.id)
            .where(*conditions)
        )

        total = self.session.scalar(
            select(func.count()).select_from(base.with_only_columns(SatelliteScene.id).subquery())
        )

        stmt = (
            base.order_by(SatelliteScene.acquisition_datetime.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = [(scene, link) for scene, link in self.session.execute(stmt)]
        return rows, total or 0

    def list_discovery_runs_for_site(
        self,
        site_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[SceneDiscoveryRun], int]:
        base = select(SceneDiscoveryRun).where(SceneDiscoveryRun.monitoring_site_id == site_id)

        total = self.session.scalar(
            select(func.count()).select_from(base.with_only_columns(SceneDiscoveryRun.id).subquery())
        )

        stmt = base.order_by(SceneDiscoveryRun.started_at.desc()).limit(limit).offset(offset)
        runs = list(self.session.scalars(stmt))
        return runs, total or 0
