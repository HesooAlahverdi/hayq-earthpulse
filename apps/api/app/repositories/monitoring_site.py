import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.monitoring_site import MonitoringSite


class MonitoringSiteRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_all(self) -> list[MonitoringSite]:
        stmt = select(MonitoringSite).order_by(MonitoringSite.created_at)
        return list(self.session.scalars(stmt))

    def get_by_id(self, site_id: uuid.UUID) -> MonitoringSite | None:
        return self.session.get(MonitoringSite, site_id)

    def get_by_slug(self, slug: str) -> MonitoringSite | None:
        return self.session.scalar(select(MonitoringSite).where(MonitoringSite.slug == slug))
