from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings

settings = get_settings()
API_ROOT = Path(__file__).resolve().parents[1]


def _database_reachable() -> bool:
    try:
        engine = create_engine(
            settings.database_url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 2},
        )
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except OperationalError:
        return False


pytestmark = pytest.mark.skipif(
    not _database_reachable(),
    reason="no reachable PostgreSQL database configured via DATABASE_URL",
)


def test_alembic_upgrade_creates_monitoring_sites_table() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "head")

    engine = create_engine(settings.database_url)
    try:
        inspector = inspect(engine)
        assert "monitoring_sites" in inspector.get_table_names()

        columns = {c["name"] for c in inspector.get_columns("monitoring_sites")}
        assert {
            "id",
            "name",
            "slug",
            "site_type",
            "operational_status",
            "marz",
            "location",
            "boundary",
            "data_quality",
            "is_demo",
            "created_at",
            "updated_at",
        } <= columns

        index_names = {idx["name"] for idx in inspector.get_indexes("monitoring_sites")}
        assert "ix_monitoring_sites_location" in index_names
        assert "ix_monitoring_sites_boundary" in index_names
        assert "ix_monitoring_sites_slug" in index_names
        assert "ix_monitoring_sites_site_type" in index_names
        assert "ix_monitoring_sites_marz" in index_names

        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'postgis'")
            )
            assert result.first() is not None
    finally:
        engine.dispose()


def test_alembic_upgrade_creates_provenance_tables() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "head")

    engine = create_engine(settings.database_url)
    try:
        inspector = inspect(engine)
        table_names = set(inspector.get_table_names())
        assert {"data_sources", "import_batches", "monitoring_site_sources"} <= table_names

        data_source_columns = {c["name"] for c in inspector.get_columns("data_sources")}
        assert {
            "id",
            "name",
            "organization",
            "source_url",
            "license_name",
            "license_url",
            "retrieved_at",
            "publication_date",
            "source_type",
            "geographic_scope",
            "notes",
            "checksum",
            "created_at",
            "updated_at",
        } <= data_source_columns

        import_batch_columns = {c["name"] for c in inspector.get_columns("import_batches")}
        assert {
            "id",
            "data_source_id",
            "filename",
            "checksum",
            "status",
            "total_records",
            "accepted_records",
            "rejected_records",
            "validation_report",
            "created_at",
            "completed_at",
        } <= import_batch_columns

        site_source_columns = {c["name"] for c in inspector.get_columns("monitoring_site_sources")}
        assert {
            "monitoring_site_id",
            "data_source_id",
            "source_record_id",
            "evidence_url",
            "verification_notes",
            "verified_at",
        } <= site_source_columns

        site_source_pk = inspector.get_pk_constraint("monitoring_site_sources")
        assert set(site_source_pk["constrained_columns"]) == {
            "monitoring_site_id",
            "data_source_id",
        }
    finally:
        engine.dispose()


def test_alembic_upgrade_creates_satellite_scene_tables() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(API_ROOT / "alembic.ini"))
    command.upgrade(config, "head")

    engine = create_engine(settings.database_url)
    try:
        inspector = inspect(engine)
        table_names = set(inspector.get_table_names())
        assert {"satellite_scenes", "site_scene_links", "scene_discovery_runs"} <= table_names

        scene_columns = {c["name"] for c in inspector.get_columns("satellite_scenes")}
        assert {
            "id",
            "provider",
            "collection",
            "external_item_id",
            "platform",
            "constellation",
            "acquisition_datetime",
            "geometry",
            "bbox",
            "cloud_cover",
            "orbit_direction",
            "relative_orbit",
            "processing_level",
            "asset_metadata",
            "source_url",
            "raw_stac_item",
            "discovered_at",
            "checksum",
        } <= scene_columns

        scene_unique_constraints = inspector.get_unique_constraints("satellite_scenes")
        assert any(
            set(uc["column_names"]) == {"provider", "collection", "external_item_id"}
            for uc in scene_unique_constraints
        )

        link_columns = {c["name"] for c in inspector.get_columns("site_scene_links")}
        assert {
            "monitoring_site_id",
            "satellite_scene_id",
            "intersects_aoi",
            "distance_to_site_m",
            "created_at",
            "suitable_for_analysis",
            "suitability_notes",
        } <= link_columns

        link_unique_constraints = inspector.get_unique_constraints("site_scene_links")
        assert any(
            set(uc["column_names"]) == {"monitoring_site_id", "satellite_scene_id"}
            for uc in link_unique_constraints
        )

        run_columns = {c["name"] for c in inspector.get_columns("scene_discovery_runs")}
        assert {
            "id",
            "monitoring_site_id",
            "provider",
            "collection",
            "date_from",
            "date_to",
            "search_geometry",
            "filters",
            "status",
            "items_found",
            "items_stored",
            "error_message",
            "started_at",
            "completed_at",
        } <= run_columns

        index_names = {idx["name"] for idx in inspector.get_indexes("satellite_scenes")}
        assert "ix_satellite_scenes_geometry" in index_names
    finally:
        engine.dispose()
