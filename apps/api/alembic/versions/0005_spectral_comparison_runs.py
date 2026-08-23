"""create spectral comparison runs table

Revision ID: 0005_spectral_comparison_runs
Revises: 0004_scene_quality_assessments
Create Date: 2026-08-23

"""

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM as PGEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

# revision identifiers, used by Alembic.
revision = "0005_spectral_comparison_runs"
down_revision = "0004_scene_quality_assessments"
branch_labels = None
depends_on = None

spectral_comparison_status_enum = sa.Enum(
    "completed",
    "failed",
    name="spectral_comparison_status",
)


def upgrade() -> None:
    spectral_comparison_status_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "spectral_comparison_runs",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column(
            "monitoring_site_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("monitoring_sites.id"),
            nullable=False,
        ),
        sa.Column(
            "before_scene_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("satellite_scenes.id"),
            nullable=False,
        ),
        sa.Column(
            "after_scene_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("satellite_scenes.id"),
            nullable=False,
        ),
        sa.Column(
            "control_scene_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("satellite_scenes.id"),
            nullable=True,
        ),
        sa.Column("algorithm_name", sa.String(length=128), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column(
            "aoi_geometry",
            geoalchemy2.Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("aoi_label", sa.String(length=255), nullable=False),
        sa.Column("target_resolution_m", sa.Integer(), nullable=False),
        sa.Column(
            "mask_definition", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column(
            "band_definitions", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column(
            "processing_parameters", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column(
            "status",
            PGEnum(
                "completed", "failed", name="spectral_comparison_status", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("result_summary", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("bytes_read", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.UniqueConstraint(
            "monitoring_site_id",
            "before_scene_id",
            "after_scene_id",
            "aoi_label",
            "algorithm_version",
            name="uq_spectral_comparison_runs_site_scenes_aoi_version",
        ),
    )
    op.create_index(
        "ix_spectral_comparison_runs_monitoring_site_id",
        "spectral_comparison_runs",
        ["monitoring_site_id"],
    )
    op.create_index(
        "ix_spectral_comparison_runs_before_scene_id",
        "spectral_comparison_runs",
        ["before_scene_id"],
    )
    op.create_index(
        "ix_spectral_comparison_runs_after_scene_id",
        "spectral_comparison_runs",
        ["after_scene_id"],
    )


def downgrade() -> None:
    op.drop_table("spectral_comparison_runs")
    spectral_comparison_status_enum.drop(op.get_bind(), checkfirst=True)
