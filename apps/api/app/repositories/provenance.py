import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.provenance import DataSource, MonitoringSiteSource, SourceType

# Source types that alone are not sufficient to call a site "verified" --
# see docs/verification-workflow.md.
UNTRUSTED_SOURCE_TYPES = {SourceType.UNVERIFIED_COMMUNITY_REPORT}


@dataclass
class ProvenanceSummary:
    supporting_source_count: int
    last_verified_at: datetime | None
    has_sufficient_verification: bool


EMPTY_PROVENANCE_SUMMARY = ProvenanceSummary(
    supporting_source_count=0, last_verified_at=None, has_sufficient_verification=False
)


class ProvenanceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_sources(self) -> list[DataSource]:
        stmt = select(DataSource).order_by(DataSource.name)
        return list(self.session.scalars(stmt))

    def get_source(self, source_id: uuid.UUID) -> DataSource | None:
        return self.session.get(DataSource, source_id)

    def list_site_sources(
        self, site_id: uuid.UUID
    ) -> list[tuple[MonitoringSiteSource, DataSource]]:
        stmt = (
            select(MonitoringSiteSource, DataSource)
            .join(DataSource, MonitoringSiteSource.data_source_id == DataSource.id)
            .where(MonitoringSiteSource.monitoring_site_id == site_id)
            .order_by(DataSource.name)
        )
        return list(self.session.execute(stmt))

    def get_provenance_summary(self, site_id: uuid.UUID) -> ProvenanceSummary:
        return self.get_provenance_summaries([site_id]).get(site_id, EMPTY_PROVENANCE_SUMMARY)

    def get_provenance_summaries(
        self, site_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, ProvenanceSummary]:
        if not site_ids:
            return {}

        counts_stmt = (
            select(
                MonitoringSiteSource.monitoring_site_id,
                func.count(MonitoringSiteSource.data_source_id),
                func.max(MonitoringSiteSource.verified_at),
            )
            .where(MonitoringSiteSource.monitoring_site_id.in_(site_ids))
            .group_by(MonitoringSiteSource.monitoring_site_id)
        )
        counts: dict[uuid.UUID, tuple[int, datetime | None]] = {
            site_id: (count, last_verified)
            for site_id, count, last_verified in self.session.execute(counts_stmt)
        }

        # A site has "sufficient verification" if at least one linked source
        # is both human-verified (verified_at set) and not from an
        # untrusted/unverified-community source type.
        trust_stmt = (
            select(MonitoringSiteSource.monitoring_site_id)
            .join(DataSource, MonitoringSiteSource.data_source_id == DataSource.id)
            .where(
                MonitoringSiteSource.monitoring_site_id.in_(site_ids),
                MonitoringSiteSource.verified_at.is_not(None),
                DataSource.source_type.notin_(UNTRUSTED_SOURCE_TYPES),
            )
            .distinct()
        )
        sufficiently_verified = set(self.session.scalars(trust_stmt))

        summaries: dict[uuid.UUID, ProvenanceSummary] = {}
        for site_id in site_ids:
            count, last_verified = counts.get(site_id, (0, None))
            summaries[site_id] = ProvenanceSummary(
                supporting_source_count=count,
                last_verified_at=last_verified,
                has_sufficient_verification=site_id in sufficiently_verified,
            )
        return summaries
