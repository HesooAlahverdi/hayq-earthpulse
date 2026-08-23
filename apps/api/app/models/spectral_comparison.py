"""Schema/model infrastructure for exploratory spectral comparison
(Milestone 5C-1).

`spectral_comparison_runs` stores results of a before/after multi-band
spectral index comparison over a site's *search* AOI. This milestone adds
the table and model so a future real run has somewhere to persist, but the
live Milestone 5C-1 run itself is dry-run only -- see
app/services/spectral/comparison.py and docs/spectral-comparison.md. No
row in this table implies an environmental, pollution, stability,
leakage, or safety conclusion -- see `result_summary`'s documented shape.
"""

import enum
import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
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


class SpectralComparisonStatus(str, enum.Enum):
    COMPLETED = "completed"
    FAILED = "failed"


class SpectralComparisonRun(Base):
    """One row per (site, before scene, after scene, AOI, algorithm_version)
    exploratory spectral comparison. Never created for a `--dry-run`
    invocation -- see app/services/spectral/comparison.py.
    """

    __tablename__ = "spectral_comparison_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    monitoring_site_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("monitoring_sites.id"), nullable=False, index=True
    )
    before_scene_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("satellite_scenes.id"), nullable=False, index=True
    )
    after_scene_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("satellite_scenes.id"), nullable=False, index=True
    )
    # Optional same-day cross-platform control scene (see
    # docs/spectral-comparison.md) -- never used as the primary before/after
    # comparison pair.
    control_scene_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("satellite_scenes.id"), nullable=True
    )
    algorithm_name: Mapped[str] = mapped_column(String(128), nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    aoi_geometry: Mapped[str] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False
    )
    # Restates, on every row, that this is a search AOI only -- not a
    # facility boundary, impact zone, or risk zone.
    aoi_label: Mapped[str] = mapped_column(String(255), nullable=False)
    target_resolution_m: Mapped[int] = mapped_column(Integer, nullable=False)
    # SCL classes excluded from the analysis mask (no-data,
    # saturated/defective, cloud shadow, medium/high cloud, cirrus,
    # snow/ice) -- see app/services/spectral/masking.py.
    mask_definition: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Band identifiers used (B02/B03/B04/B08/B11/B12/SCL) and the native
    # resolution/resampling method applied to each.
    band_definitions: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Grid/CRS/resampling/reflectance-scaling/masking parameters actually
    # used for this run, e.g. source/target CRS, grid extent, width/height,
    # resampling method per band, nodata handling, reflectance scale/offset
    # and where it was sourced from.
    processing_parameters: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[SpectralComparisonStatus] = mapped_column(
        Enum(
            SpectralComparisonStatus,
            name="spectral_comparison_status",
            native_enum=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    # Descriptive statistics only (per-index, per-date valid pixel count,
    # median/mean/std, percentiles, before/after median difference, robust
    # effect size) -- see app/services/spectral/statistics.py. Never a
    # pollution/leakage/damage/anomaly/risk label; differences are recorded
    # only as "observed spectral differences within the exploratory search
    # AOI".
    result_summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    bytes_read: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "monitoring_site_id",
            "before_scene_id",
            "after_scene_id",
            "aoi_label",
            "algorithm_version",
            name="uq_spectral_comparison_runs_site_scenes_aoi_version",
        ),
    )
