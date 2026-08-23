import enum
import uuid
from typing import Any

from app.models.provenance import DataSource, MonitoringSiteSource
from app.schemas.provenance import (
    DataSourceRead,
    MonitoringSiteSourceList,
    MonitoringSiteSourceRead,
)


def _enum_value(value: Any) -> Any:
    return value.value if isinstance(value, enum.Enum) else value


def to_data_source_read(source: DataSource) -> DataSourceRead:
    return DataSourceRead(
        id=source.id,
        name=source.name,
        organization=source.organization,
        source_url=source.source_url,
        license_name=source.license_name,
        license_url=source.license_url,
        retrieved_at=source.retrieved_at,
        publication_date=source.publication_date,
        source_type=_enum_value(source.source_type),
        geographic_scope=source.geographic_scope,
        notes=source.notes,
        checksum=source.checksum,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


def to_site_sources(
    site_id: uuid.UUID, links: list[tuple[MonitoringSiteSource, DataSource]]
) -> MonitoringSiteSourceList:
    return MonitoringSiteSourceList(
        monitoring_site_id=site_id,
        sources=[
            MonitoringSiteSourceRead(
                data_source=to_data_source_read(source),
                source_record_id=link.source_record_id,
                evidence_url=link.evidence_url,
                verification_notes=link.verification_notes,
                verified_at=link.verified_at,
            )
            for link, source in links
        ],
    )
