from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class GeoJSONGeometry(BaseModel):
    type: str
    coordinates: Any


class MonitoringSiteProperties(BaseModel):
    name: str
    slug: str
    site_type: str
    operational_status: str
    marz: str
    municipality: str | None
    boundary: GeoJSONGeometry | None
    source_name: str | None
    source_url: str | None
    data_quality: str
    supporting_source_count: int
    last_verified_at: datetime | None
    is_demo: bool
    created_at: datetime
    updated_at: datetime


class MonitoringSiteFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: GeoJSONGeometry | None
    properties: MonitoringSiteProperties


class MonitoringSiteFeatureCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[MonitoringSiteFeature]
