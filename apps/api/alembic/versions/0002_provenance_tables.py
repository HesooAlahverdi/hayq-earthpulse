"""create data source provenance tables

Revision ID: 0002_provenance_tables
Revises: 0001_monitoring_sites
Create Date: 2026-08-22

"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

# revision identifiers, used by Alembic.
revision = "0002_provenance_tables"
down_revision = "0001_monitoring_sites"
branch_labels = None
depends_on = None

source_type_enum = sa.Enum(
    "official_government",
    "international_organization",
    "peer_reviewed_research",
    "company_disclosure",
    "ngo_open_data",
    "unverified_community_report",
    name="source_type",
)
import_batch_status_enum = sa.Enum(
    "pending",
    "validated",
    "imported",
    "rejected",
    name="import_batch_status",
)


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("organization", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        sa.Column("license_name", sa.String(length=255), nullable=True),
        sa.Column("license_url", sa.String(length=1024), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("source_type", source_type_enum, nullable=False),
        sa.Column("geographic_scope", sa.String(length=255), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("checksum", sa.String(length=64), nullable=True),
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
    op.create_index("ix_data_sources_source_type", "data_sources", ["source_type"])

    op.create_table(
        "import_batches",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column(
            "data_source_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("data_sources.id"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(length=512), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            import_batch_status_enum,
            nullable=False,
            server_default="pending",
        ),
        sa.Column("total_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "validation_report",
            JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_import_batches_data_source_id", "import_batches", ["data_source_id"])
    op.create_index("ix_import_batches_checksum", "import_batches", ["checksum"])

    op.create_table(
        "monitoring_site_sources",
        sa.Column(
            "monitoring_site_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("monitoring_sites.id"),
            primary_key=True,
        ),
        sa.Column(
            "data_source_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("data_sources.id"),
            primary_key=True,
        ),
        sa.Column("source_record_id", sa.String(length=255), nullable=True),
        sa.Column("evidence_url", sa.String(length=1024), nullable=True),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_monitoring_site_sources_data_source_id",
        "monitoring_site_sources",
        ["data_source_id"],
    )


def downgrade() -> None:
    op.drop_table("monitoring_site_sources")

    op.drop_table("import_batches")
    import_batch_status_enum.drop(op.get_bind(), checkfirst=True)

    op.drop_table("data_sources")
    source_type_enum.drop(op.get_bind(), checkfirst=True)
