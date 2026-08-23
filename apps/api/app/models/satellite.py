"""Satellite scene discovery and metadata catalog (Milestone 5A).

These tables store STAC (SpatioTemporal Asset Catalog) *metadata only* --
no raster pixels are ever downloaded or stored here. See
docs/satellite-catalog.md for the schema rationale, the search-AOI
disclaimer, and the provider-fallback configuration.
"""

import enum
import uuid
from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StacProvider(str, enum.Enum):
    COPERNICUS = "copernicus"
    PLANETARY_COMPUTER = "planetary_computer"


class SceneDiscoveryStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    VALIDATED = "validated"
    COMPLETED = "completed"
    FAILED = "failed"


def _stac_provider_column(**kwargs) -> Mapped[StacProvider]:
    return mapped_column(
        Enum(
            StacProvider,
            name="stac_provider",
            native_enum=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        **kwargs,
    )


class SatelliteScene(Base):
    """One row per unique satellite scene (STAC item) discovered from a
    provider. Metadata only -- `asset_metadata`/`raw_stac_item` record asset
    names/hrefs/types for reproducibility, never fetched raster bytes.
    """

    __tablename__ = "satellite_scenes"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    provider: Mapped[StacProvider] = _stac_provider_column(nullable=False, index=True)
    collection: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    external_item_id: Mapped[str] = mapped_column(String(512), nullable=False)
    platform: Mapped[str | None] = mapped_column(String(255), nullable=True)
    constellation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    acquisition_datetime: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    # The scene's own footprint, as published by the provider -- not a site
    # boundary or AOI. Spatial index created explicitly in the migration
    # (see MonitoringSite.location/boundary for the same convention).
    geometry: Mapped[str] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False
    )
    bbox: Mapped[list] = mapped_column(JSONB, nullable=False)
    cloud_cover: Mapped[float | None] = mapped_column(Float, nullable=True)
    orbit_direction: Mapped[str | None] = mapped_column(String(32), nullable=True)
    relative_orbit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_level: Mapped[str | None] = mapped_column(String(64), nullable=True)
    asset_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    # The full, unmodified STAC item as returned by the provider, kept for
    # reproducibility/audit -- every derived column above is extracted from
    # this, never the other way around.
    raw_stac_item: Mapped[dict] = mapped_column(JSONB, nullable=False)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "collection",
            "external_item_id",
            name="uq_satellite_scenes_provider_collection_item",
        ),
    )


class SiteSceneLink(Base):
    """Many-to-many join recording which monitoring site(s) a scene was
    discovered for, plus link-specific metadata. `suitable_for_analysis`/
    `suitability_notes` are deliberately nullable and never auto-populated
    by discovery -- that judgment is out of scope for Milestone 5A, which
    only catalogs metadata and draws no analytical or risk conclusions.
    """

    __tablename__ = "site_scene_links"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    monitoring_site_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("monitoring_sites.id"), nullable=False, index=True
    )
    satellite_scene_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("satellite_scenes.id"), nullable=False, index=True
    )
    intersects_aoi: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    distance_to_site_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    suitable_for_analysis: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    suitability_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "monitoring_site_id",
            "satellite_scene_id",
            name="uq_site_scene_links_site_scene",
        ),
    )


class SceneDiscoveryRun(Base):
    """One row per attempted `discover_scenes` run against a site, mirroring
    the `import_batches` audit-trail pattern: kept even for failed runs so
    every discovery attempt is auditable. Never written for a --dry-run
    invocation -- see docs/satellite-catalog.md.
    """

    __tablename__ = "scene_discovery_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    monitoring_site_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("monitoring_sites.id"), nullable=False, index=True
    )
    provider: Mapped[StacProvider] = _stac_provider_column(nullable=False)
    collection: Mapped[str] = mapped_column(String(255), nullable=False)
    date_from: Mapped[date] = mapped_column(Date, nullable=False)
    date_to: Mapped[date] = mapped_column(Date, nullable=False)
    # The search AOI (GeoJSON geometry), e.g. a 5 km buffer around a site
    # point. This is a SEARCH AOI ONLY -- never a facility boundary, impact
    # zone, or risk zone. See docs/satellite-catalog.md.
    search_geometry: Mapped[dict] = mapped_column(JSONB, nullable=False)
    filters: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[SceneDiscoveryStatus] = mapped_column(
        Enum(
            SceneDiscoveryStatus,
            name="scene_discovery_status",
            native_enum=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=SceneDiscoveryStatus.PENDING,
    )
    items_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    items_stored: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
