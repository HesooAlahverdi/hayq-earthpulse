"""enable postgis and create monitoring_sites

Revision ID: 0001_monitoring_sites
Revises:
Create Date: 2026-08-22

"""

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

# revision identifiers, used by Alembic.
revision = "0001_monitoring_sites"
down_revision = None
branch_labels = None
depends_on = None

site_type_enum = sa.Enum(
    "tailings_facility",
    "mine",
    "river_segment",
    "lake",
    "landfill",
    "forest_zone",
    "other",
    name="site_type",
)
operational_status_enum = sa.Enum(
    "active",
    "inactive",
    "closed",
    "unknown",
    name="operational_status",
)
data_quality_enum = sa.Enum(
    "verified",
    "provisional",
    "synthetic",
    name="data_quality",
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    # The three sa.Enum columns below create their Postgres ENUM types
    # automatically as part of create_table; creating them again here would
    # raise DuplicateObject.
    op.create_table(
        "monitoring_sites",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=255), nullable=False, unique=True),
        sa.Column("site_type", site_type_enum, nullable=False),
        sa.Column(
            "operational_status",
            operational_status_enum,
            nullable=False,
            server_default="unknown",
        ),
        sa.Column("marz", sa.String(length=255), nullable=False),
        sa.Column("municipality", sa.String(length=255), nullable=True),
        sa.Column(
            "location",
            geoalchemy2.Geometry(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column(
            "boundary",
            geoalchemy2.Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False),
            nullable=True,
        ),
        sa.Column("source_name", sa.String(length=255), nullable=True),
        sa.Column("source_url", sa.String(length=512), nullable=True),
        sa.Column(
            "data_quality",
            data_quality_enum,
            nullable=False,
            server_default="provisional",
        ),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    op.create_index("ix_monitoring_sites_slug", "monitoring_sites", ["slug"])
    op.create_index("ix_monitoring_sites_site_type", "monitoring_sites", ["site_type"])
    op.create_index("ix_monitoring_sites_marz", "monitoring_sites", ["marz"])
    op.create_index(
        "ix_monitoring_sites_location",
        "monitoring_sites",
        ["location"],
        postgresql_using="gist",
    )
    op.create_index(
        "ix_monitoring_sites_boundary",
        "monitoring_sites",
        ["boundary"],
        postgresql_using="gist",
    )


def downgrade() -> None:
    op.drop_table("monitoring_sites")

    bind = op.get_bind()
    data_quality_enum.drop(bind, checkfirst=True)
    operational_status_enum.drop(bind, checkfirst=True)
    site_type_enum.drop(bind, checkfirst=True)
