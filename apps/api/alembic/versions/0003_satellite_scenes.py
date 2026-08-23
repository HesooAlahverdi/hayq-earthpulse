"""create satellite scene discovery and metadata catalog tables

Revision ID: 0003_satellite_scenes
Revises: 0002_provenance_tables
Create Date: 2026-08-22

"""

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ENUM as PGEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

# revision identifiers, used by Alembic.
revision = "0003_satellite_scenes"
down_revision = "0002_provenance_tables"
branch_labels = None
depends_on = None

# Shared by both satellite_scenes.provider and scene_discovery_runs.provider
# -- created once explicitly (create_type=False on the columns below) so
# create_table doesn't try to CREATE TYPE it twice.
stac_provider_enum = sa.Enum(
    "copernicus",
    "planetary_computer",
    name="stac_provider",
)
scene_discovery_status_enum = sa.Enum(
    "pending",
    "running",
    "validated",
    "completed",
    "failed",
    name="scene_discovery_status",
)


def upgrade() -> None:
    bind = op.get_bind()
    stac_provider_enum.create(bind, checkfirst=True)

    op.create_table(
        "satellite_scenes",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column(
            "provider",
            PGEnum(
                "copernicus", "planetary_computer", name="stac_provider", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("collection", sa.String(length=255), nullable=False),
        sa.Column("external_item_id", sa.String(length=512), nullable=False),
        sa.Column("platform", sa.String(length=255), nullable=True),
        sa.Column("constellation", sa.String(length=255), nullable=True),
        sa.Column("acquisition_datetime", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "geometry",
            geoalchemy2.Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("bbox", JSONB(), nullable=False),
        sa.Column("cloud_cover", sa.Float(), nullable=True),
        sa.Column("orbit_direction", sa.String(length=32), nullable=True),
        sa.Column("relative_orbit", sa.Integer(), nullable=True),
        sa.Column("processing_level", sa.String(length=64), nullable=True),
        sa.Column("asset_metadata", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("source_url", sa.String(length=1024), nullable=True),
        sa.Column("raw_stac_item", JSONB(), nullable=False),
        sa.Column(
            "discovered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.UniqueConstraint(
            "provider",
            "collection",
            "external_item_id",
            name="uq_satellite_scenes_provider_collection_item",
        ),
    )
    op.create_index("ix_satellite_scenes_provider", "satellite_scenes", ["provider"])
    op.create_index("ix_satellite_scenes_collection", "satellite_scenes", ["collection"])
    op.create_index(
        "ix_satellite_scenes_acquisition_datetime", "satellite_scenes", ["acquisition_datetime"]
    )
    op.create_index(
        "ix_satellite_scenes_geometry",
        "satellite_scenes",
        ["geometry"],
        postgresql_using="gist",
    )

    op.create_table(
        "site_scene_links",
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
        sa.Column("intersects_aoi", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("distance_to_site_m", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("suitable_for_analysis", sa.Boolean(), nullable=True),
        sa.Column("suitability_notes", sa.Text(), nullable=True),
        sa.UniqueConstraint(
            "monitoring_site_id",
            "satellite_scene_id",
            name="uq_site_scene_links_site_scene",
        ),
    )
    op.create_index(
        "ix_site_scene_links_monitoring_site_id", "site_scene_links", ["monitoring_site_id"]
    )
    op.create_index(
        "ix_site_scene_links_satellite_scene_id", "site_scene_links", ["satellite_scene_id"]
    )

    scene_discovery_status_enum.create(bind, checkfirst=True)
    op.create_table(
        "scene_discovery_runs",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column(
            "monitoring_site_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("monitoring_sites.id"),
            nullable=False,
        ),
        sa.Column(
            "provider",
            PGEnum(
                "copernicus", "planetary_computer", name="stac_provider", create_type=False
            ),
            nullable=False,
        ),
        sa.Column("collection", sa.String(length=255), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=False),
        sa.Column("date_to", sa.Date(), nullable=False),
        sa.Column("search_geometry", JSONB(), nullable=False),
        sa.Column("filters", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column(
            "status",
            PGEnum(
                "pending",
                "running",
                "validated",
                "completed",
                "failed",
                name="scene_discovery_status",
                create_type=False,
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("items_found", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("items_stored", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_scene_discovery_runs_monitoring_site_id",
        "scene_discovery_runs",
        ["monitoring_site_id"],
    )


def downgrade() -> None:
    op.drop_table("scene_discovery_runs")
    scene_discovery_status_enum.drop(op.get_bind(), checkfirst=True)

    op.drop_table("site_scene_links")

    op.drop_table("satellite_scenes")
    stac_provider_enum.drop(op.get_bind(), checkfirst=True)
