"""create spectral comparison artifacts table

Revision ID: 0006_spectral_artifacts
Revises: 0005_spectral_comparison_runs
Create Date: 2026-08-23

"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

# revision identifiers, used by Alembic.
# Kept <=32 chars: alembic_version.version_num is varchar(32) in this
# project's schema (Alembic's own default column length).
revision = "0006_spectral_artifacts"
down_revision = "0005_spectral_comparison_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "spectral_comparison_artifacts",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column(
            "comparison_run_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("spectral_comparison_runs.id"),
            nullable=False,
        ),
        sa.Column("artifact_type", sa.String(length=64), nullable=False),
        sa.Column("relative_path", sa.String(length=1024), nullable=False),
        sa.Column("media_type", sa.String(length=128), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "comparison_run_id",
            "artifact_type",
            name="uq_spectral_comparison_artifacts_run_type",
        ),
    )
    op.create_index(
        "ix_spectral_comparison_artifacts_comparison_run_id",
        "spectral_comparison_artifacts",
        ["comparison_run_id"],
    )


def downgrade() -> None:
    op.drop_table("spectral_comparison_artifacts")
