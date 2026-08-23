import enum
import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, DateTime, Enum, String, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SiteType(str, enum.Enum):
    TAILINGS_FACILITY = "tailings_facility"
    MINE = "mine"
    RIVER_SEGMENT = "river_segment"
    LAKE = "lake"
    LANDFILL = "landfill"
    FOREST_ZONE = "forest_zone"
    OTHER = "other"


class OperationalStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    CLOSED = "closed"
    UNKNOWN = "unknown"


class DataQuality(str, enum.Enum):
    VERIFIED = "verified"
    PROVISIONAL = "provisional"
    SYNTHETIC = "synthetic"


class MonitoringSite(Base):
    __tablename__ = "monitoring_sites"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    site_type: Mapped[SiteType] = mapped_column(
        Enum(
            SiteType,
            name="site_type",
            native_enum=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        index=True,
    )
    operational_status: Mapped[OperationalStatus] = mapped_column(
        Enum(
            OperationalStatus,
            name="operational_status",
            native_enum=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=OperationalStatus.UNKNOWN,
    )
    marz: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    municipality: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Spatial indexes are created explicitly in the Alembic migration, so the
    # GIST index is not auto-managed here (spatial_index=False avoids a
    # second, untracked index if metadata.create_all() is ever used).
    location: Mapped[str] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    boundary: Mapped[str | None] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True
    )
    source_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    data_quality: Mapped[DataQuality] = mapped_column(
        Enum(
            DataQuality,
            name="data_quality",
            native_enum=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=DataQuality.PROVISIONAL,
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
