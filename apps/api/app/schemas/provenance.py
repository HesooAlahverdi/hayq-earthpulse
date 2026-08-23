import uuid
from datetime import date, datetime

from pydantic import BaseModel


class DataSourceRead(BaseModel):
    id: uuid.UUID
    name: str
    organization: str
    source_url: str
    license_name: str | None
    license_url: str | None
    retrieved_at: datetime
    publication_date: date | None
    source_type: str
    geographic_scope: str
    notes: str | None
    checksum: str | None
    created_at: datetime
    updated_at: datetime


class DataSourceList(BaseModel):
    sources: list[DataSourceRead]


class MonitoringSiteSourceRead(BaseModel):
    data_source: DataSourceRead
    source_record_id: str | None
    evidence_url: str | None
    verification_notes: str | None
    verified_at: datetime | None


class MonitoringSiteSourceList(BaseModel):
    monitoring_site_id: uuid.UUID
    sources: list[MonitoringSiteSourceRead]
