"""create scene quality assessments table

Revision ID: 0004_scene_quality_assessments
Revises: 0003_satellite_scenes
Create Date: 2026-08-22

"""

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM as PGEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

# revision identifiers, used by Alembic.
revision = "0004_scene_quality_assessments"
down_revision = "0003_satellite_scenes"
branch_labels = None
depends_on = None

quality_assessment_status_enum = sa.Enum(
    "completed",
    "failed",
    name="quality_assessment_status",
)


def upgrade() -> None:
    quality_assessment_status_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "scene_quality_assessments",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column(
            "monitoring_site_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("monitoring_sites.id"),
            nullable=False,
        ),
        sa.Column(
            "satellite_scene_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("satellite_scenes.id"),
            nullable=False,
        ),
        sa.Column("assessment_type", sa.String(length=64), nullable=False),
        sa.Column("algorithm_name", sa.String(length=128), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column(
            "aoi_geometry",
            geoalchemy2.Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("aoi_label", sa.String(length=255), nullable=False),
        sa.Column("source_provider", sa.String(length=32), nullable=False),
        sa.Column("matched_provider_item_id", sa.String(length=512), nullable=True),
        sa.Column("match_method", sa.String(length=255), nullable=False),
        sa.Column("match_confidence", sa.String(length=32), nullable=False),
        sa.Column("scl_asset_url", sa.String(length=1024), nullable=True),
        sa.Column("total_pixels", sa.Integer(), nullable=True),
        sa.Column("valid_pixels", sa.Integer(), nullable=True),
        sa.Column("class_counts", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("no_data_fraction", sa.Float(), nullable=True),
        sa.Column("cloud_shadow_fraction", sa.Float(), nullable=True),
        sa.Column("medium_cloud_fraction", sa.Float(), nullable=True),
        sa.Column("high_cloud_fraction", sa.Float(), nullable=True),
        sa.Column("cirrus_fraction", sa.Float(), nullable=True),
        sa.Column("snow_ice_fraction", sa.Float(), nullable=True),
        sa.Column("combined_obstructed_fraction", sa.Float(), nullable=True),
        sa.Column("clear_observation_fraction", sa.Float(), nullable=True),
        sa.Column("bytes_read", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "status",
            PGEnum("completed", "failed", name="quality_assessment_status", create_type=False),
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "assessed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "satellite_scene_id",
            "monitoring_site_id",
            "aoi_label",
            "algorithm_version",
            name="uq_scene_quality_assessments_scene_site_aoi_version",
        ),
    )
    op.create_index(
        "ix_scene_quality_assessments_monitoring_site_id",
        "scene_quality_assessments",
        ["monitoring_site_id"],
    )
    op.create_index(
        "ix_scene_quality_assessments_satellite_scene_id",
        "scene_quality_assessments",
        ["satellite_scene_id"],
    )
    op.create_index(
        "ix_scene_quality_assessments_aoi_geometry",
        "scene_quality_assessments",
        ["aoi_geometry"],
        postgresql_using="gist",
    )


def downgrade() -> None:
    op.drop_table("scene_quality_assessments")
    quality_assessment_status_enum.drop(op.get_bind(), checkfirst=True)
