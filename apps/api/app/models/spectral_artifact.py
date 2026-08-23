"""Derived preview artifacts for a persisted spectral comparison
(Milestone 5C-2).

Rows here describe files under the configured derived-data root
(`Settings.derived_data_root`) only -- never a raw satellite band, a
signed provider URL, a temporary provider credential, or a complete SAFE
product. See app/services/spectral/publish.py and
app/services/spectral/artifact_paths.py for the path-safety guarantees
this table's `relative_path` column depends on.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SpectralComparisonArtifact(Base):
    """One row per generated preview file for one
    `spectral_comparison_runs` row. `relative_path` is always relative to
    `Settings.derived_data_root` -- resolved and validated (never allowed
    to escape that root) by `app/services/spectral/artifact_paths.py`
    before any file is read or written.
    """

    __tablename__ = "spectral_comparison_artifacts"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    comparison_run_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("spectral_comparison_runs.id"), nullable=False, index=True
    )
    # e.g. "before_rgb", "after_false_color", "index_ndvi_before",
    # "index_ndvi_difference", "valid_pixel_mask" -- matches the preview
    # file's own basename (without extension).
    artifact_type: Mapped[str] = mapped_column(String(64), nullable=False)
    relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "comparison_run_id",
            "artifact_type",
            name="uq_spectral_comparison_artifacts_run_type",
        ),
    )
