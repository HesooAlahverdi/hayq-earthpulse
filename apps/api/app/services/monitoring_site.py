import enum
import uuid
from typing import Any

from geoalchemy2.shape import to_shape
from shapely.geometry import mapping

from app.models.monitoring_site import DataQuality, MonitoringSite
from app.repositories.provenance import EMPTY_PROVENANCE_SUMMARY, ProvenanceSummary
from app.schemas.monitoring_site import (
    GeoJSONGeometry,
    MonitoringSiteFeature,
    MonitoringSiteFeatureCollection,
    MonitoringSiteProperties,
)


def _enum_value(value: Any) -> Any:
    return value.value if isinstance(value, enum.Enum) else value


def _geometry_to_geojson(geometry: Any) -> GeoJSONGeometry | None:
    if geometry is None:
        return None
    return GeoJSONGeometry(**mapping(to_shape(geometry)))


def _effective_data_quality(stored: DataQuality, provenance: ProvenanceSummary) -> DataQuality:
    """Never report a site as "verified" unless its provenance backs that
    claim up -- see docs/verification-workflow.md. This is enforced here,
    at read time, rather than trusted from whatever was written at import
    time, so a stale or mistaken "verified" flag can never leak to the API.
    """
    if stored == DataQuality.VERIFIED and not provenance.has_sufficient_verification:
        return DataQuality.PROVISIONAL
    return stored


def to_feature(
    site: MonitoringSite, provenance: ProvenanceSummary | None = None
) -> MonitoringSiteFeature:
    provenance = provenance or EMPTY_PROVENANCE_SUMMARY
    effective_quality = _effective_data_quality(site.data_quality, provenance)

    return MonitoringSiteFeature(
        id=str(site.id),
        geometry=_geometry_to_geojson(site.location),
        properties=MonitoringSiteProperties(
            name=site.name,
            slug=site.slug,
            site_type=_enum_value(site.site_type),
            operational_status=_enum_value(site.operational_status),
            marz=site.marz,
            municipality=site.municipality,
            boundary=_geometry_to_geojson(site.boundary),
            source_name=site.source_name,
            source_url=site.source_url,
            data_quality=_enum_value(effective_quality),
            supporting_source_count=provenance.supporting_source_count,
            last_verified_at=provenance.last_verified_at,
            is_demo=site.is_demo,
            created_at=site.created_at,
            updated_at=site.updated_at,
        ),
    )


def to_feature_collection(
    sites: list[MonitoringSite],
    provenance_summaries: dict[uuid.UUID, ProvenanceSummary] | None = None,
) -> MonitoringSiteFeatureCollection:
    provenance_summaries = provenance_summaries or {}
    return MonitoringSiteFeatureCollection(
        features=[to_feature(site, provenance_summaries.get(site.id)) for site in sites]
    )
