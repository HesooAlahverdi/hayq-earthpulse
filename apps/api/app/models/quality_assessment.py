"""Scene quality assessment (Milestone 5B-1).

Assesses whether a catalogued Sentinel-2 scene's Scene Classification Layer
(SCL) is usable over a site's *search* AOI -- cloud/shadow/snow obstruction
statistics only. This is deliberately a technical screening step, not an
environmental, change-detection, or risk conclusion -- see
docs/scene-quality-assessment.md.
"""

import enum
import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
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


class QualityAssessmentStatus(str, enum.Enum):
    COMPLETED = "completed"
    FAILED = "failed"


class SceneQualityAssessment(Base):
    """One row per (scene, site, AOI, algorithm_version) SCL quality
    assessment. Never created for a --dry-run invocation -- see
    app/services/quality/assessment.py.
    """

    __tablename__ = "scene_quality_assessments"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    monitoring_site_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("monitoring_sites.id"), nullable=False, index=True
    )
    satellite_scene_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("satellite_scenes.id"), nullable=False, index=True
    )
    assessment_type: Mapped[str] = mapped_column(String(64), nullable=False)
    # Describes the classification product itself (e.g. Sen2Cor / SCL), not
    # this project's own code version -- see docs/scene-quality-assessment.md
    # "Document its limitations" note.
    algorithm_name: Mapped[str] = mapped_column(String(128), nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    aoi_geometry: Mapped[str] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False
    )
    aoi_label: Mapped[str] = mapped_column(String(255), nullable=False)
    source_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    matched_provider_item_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    match_method: Mapped[str] = mapped_column(String(255), nullable=False)
    match_confidence: Mapped[str] = mapped_column(String(32), nullable=False)
    # The STABLE, unsigned asset reference only -- never a SAS-signed URL
    # with a query-string token. See docs/scene-quality-assessment.md.
    scl_asset_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    total_pixels: Mapped[int | None] = mapped_column(Integer, nullable=True)
    valid_pixels: Mapped[int | None] = mapped_column(Integer, nullable=True)
    class_counts: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    no_data_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    cloud_shadow_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    medium_cloud_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    high_cloud_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    cirrus_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    snow_ice_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    combined_obstructed_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    clear_observation_fraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    bytes_read: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[QualityAssessmentStatus] = mapped_column(
        Enum(
            QualityAssessmentStatus,
            name="quality_assessment_status",
            native_enum=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "satellite_scene_id",
            "monitoring_site_id",
            "aoi_label",
            "algorithm_version",
            name="uq_scene_quality_assessments_scene_site_aoi_version",
        ),
    )
