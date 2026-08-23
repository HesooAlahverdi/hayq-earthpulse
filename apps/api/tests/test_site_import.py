import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import delete, select

from app.models.monitoring_site import MonitoringSite
from app.models.provenance import DataSource, ImportBatch, MonitoringSiteSource, SourceType
from app.services.site_import import run_import


@pytest.fixture
def data_source(db_session):
    source = DataSource(
        name="Pytest Synthetic Registry",
        organization="Pytest Suite",
        source_url="https://example.org/pytest-registry",
        retrieved_at=datetime.now(UTC),
        source_type=SourceType.NGO_OPEN_DATA,
        geographic_scope="test-fixture",
    )
    db_session.add(source)
    db_session.commit()
    db_session.refresh(source)

    yield source

    site_ids = list(
        db_session.scalars(
            select(MonitoringSiteSource.monitoring_site_id).where(
                MonitoringSiteSource.data_source_id == source.id
            )
        )
    )
    db_session.execute(
        delete(MonitoringSiteSource).where(MonitoringSiteSource.data_source_id == source.id)
    )
    if site_ids:
        db_session.execute(delete(MonitoringSite).where(MonitoringSite.id.in_(site_ids)))
    db_session.execute(delete(ImportBatch).where(ImportBatch.data_source_id == source.id))
    db_session.execute(delete(DataSource).where(DataSource.id == source.id))
    db_session.commit()


def _write_geojson(tmp_path: Path, name: str, features: list[dict]) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    return path


def _valid_feature(slug: str, lon: float = 44.6, lat: float = 40.1, **overrides) -> dict:
    properties = {
        "name": f"Synthetic site {slug}",
        "slug": slug,
        "site_type": "river_segment",
        "operational_status": "active",
        "marz": "Synthetic Marz",
        "data_quality": "provisional",
    }
    properties.update(overrides)
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": properties,
    }


def test_valid_dry_run_makes_no_database_writes(db_session, data_source, tmp_path):
    slug = f"dry-run-{uuid.uuid4().hex[:8]}"
    file_path = _write_geojson(tmp_path, "valid.geojson", [_valid_feature(slug)])

    report = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=True)

    assert report.dry_run is True
    assert report.mode == "dry_run"
    assert report.persisted is False
    assert report.batch_status == "validated"
    assert report.accepted_records == 1
    assert report.rejected_records == 0
    assert report.records[0].status == "accepted"

    assert db_session.scalar(select(MonitoringSite).where(MonitoringSite.slug == slug)) is None
    assert (
        db_session.scalar(select(ImportBatch).where(ImportBatch.checksum == report.checksum))
        is None
    )


def test_dry_run_never_reports_imported_status_regression(db_session, data_source, tmp_path):
    """Regression test: a dry run must never report batch_status="imported",
    since "imported" implies rows were actually committed. This covers both
    a fully-valid batch and a batch where every record is rejected -- in
    neither case should anything resembling a completed import be claimed
    or persisted.
    """
    # Case 1: every record is valid.
    valid_slug = f"dry-run-regression-valid-{uuid.uuid4().hex[:8]}"
    valid_file = _write_geojson(tmp_path, "valid.geojson", [_valid_feature(valid_slug)])

    valid_report = run_import(
        db_session, file_path=valid_file, source_id=data_source.id, dry_run=True
    )

    assert valid_report.batch_status != "imported"
    assert valid_report.batch_status == "validated"
    assert valid_report.mode == "dry_run"
    assert valid_report.persisted is False
    assert valid_report.import_batch_id is None

    # Case 2: every record is invalid -- still must never claim "imported".
    invalid_file = _write_geojson(
        tmp_path, "invalid.geojson", [_valid_feature("invalid-case", site_type="not_a_real_type")]
    )

    invalid_report = run_import(
        db_session, file_path=invalid_file, source_id=data_source.id, dry_run=True
    )

    assert invalid_report.batch_status != "imported"
    assert invalid_report.mode == "dry_run"
    assert invalid_report.persisted is False
    assert invalid_report.import_batch_id is None

    # Neither case wrote an import_batches row nor a monitoring_sites row.
    assert (
        db_session.scalar(select(ImportBatch).where(ImportBatch.checksum == valid_report.checksum))
        is None
    )
    assert (
        db_session.scalar(
            select(ImportBatch).where(ImportBatch.checksum == invalid_report.checksum)
        )
        is None
    )
    assert (
        db_session.scalar(select(MonitoringSite).where(MonitoringSite.slug == valid_slug)) is None
    )


def test_valid_real_run_inserts_site_and_links_source(db_session, data_source, tmp_path):
    slug = f"real-run-{uuid.uuid4().hex[:8]}"
    file_path = _write_geojson(tmp_path, "valid.geojson", [_valid_feature(slug)])

    report = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=False)

    assert report.batch_status == "imported"
    assert report.accepted_records == 1

    site = db_session.scalar(select(MonitoringSite).where(MonitoringSite.slug == slug))
    assert site is not None
    assert site.source_name == data_source.name

    link = db_session.get(MonitoringSiteSource, (site.id, data_source.id))
    assert link is not None

    batch = db_session.scalar(select(ImportBatch).where(ImportBatch.checksum == report.checksum))
    assert batch is not None
    assert batch.status.value == "imported"
    assert batch.accepted_records == 1


def test_invalid_coordinates_are_rejected(db_session, data_source, tmp_path):
    feature = _valid_feature("bad-coords", lon=200.0, lat=40.1)
    file_path = _write_geojson(tmp_path, "bad_coords.geojson", [feature])

    report = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=True)

    assert report.accepted_records == 0
    assert report.rejected_records == 1
    record = report.records[0]
    assert record.status == "rejected"
    assert any("valid WGS84 range" in error for error in record.errors)


def test_point_outside_armenia_warns_but_is_accepted(db_session, data_source, tmp_path):
    # Paris, France -- valid WGS84 coordinates, but nowhere near Armenia.
    feature = _valid_feature("outside-armenia", lon=2.35, lat=48.85)
    file_path = _write_geojson(tmp_path, "outside.geojson", [feature])

    report = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=True)

    assert report.accepted_records == 1
    record = report.records[0]
    assert record.status == "accepted"
    assert any("outside Armenia" in warning for warning in record.warnings)


def test_missing_source_is_rejected(db_session, tmp_path):
    file_path = _write_geojson(tmp_path, "valid.geojson", [_valid_feature("no-source")])
    missing_source_id = uuid.uuid4()

    report = run_import(db_session, file_path=file_path, source_id=missing_source_id, dry_run=True)

    assert report.batch_status == "rejected"
    assert report.total_records == 0
    assert any("no data source found" in error for error in report.batch_errors)


def test_duplicate_checksum_is_rejected(db_session, data_source, tmp_path):
    file_path = _write_geojson(
        tmp_path, "dup.geojson", [_valid_feature(f"dup-{uuid.uuid4().hex[:8]}")]
    )

    first = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=False)
    assert first.batch_status == "imported"

    second = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=True)

    assert second.batch_status == "rejected"
    assert any("already imported" in error for error in second.batch_errors)


def test_duplicate_slug_within_batch_is_rejected(db_session, data_source, tmp_path):
    slug = f"batch-dup-{uuid.uuid4().hex[:8]}"
    file_path = _write_geojson(
        tmp_path,
        "batch_dup.geojson",
        [_valid_feature(slug), _valid_feature(slug)],
    )

    report = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=True)

    assert report.accepted_records == 1
    assert report.rejected_records == 1
    assert report.records[0].status == "accepted"
    assert report.records[1].status == "rejected"
    assert any("duplicate slug" in error for error in report.records[1].errors)


def test_duplicate_slug_against_existing_site_is_rejected(db_session, data_source, tmp_path):
    existing_slug = f"existing-{uuid.uuid4().hex[:8]}"
    file_path = _write_geojson(tmp_path, "existing.geojson", [_valid_feature(existing_slug)])

    first = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=False)
    assert first.batch_status == "imported"

    other_file = _write_geojson(
        tmp_path, "existing_again.geojson", [_valid_feature(existing_slug, lon=44.7)]
    )
    second = run_import(db_session, file_path=other_file, source_id=data_source.id, dry_run=True)

    assert second.accepted_records == 0
    assert second.rejected_records == 1
    assert any("already exists in the database" in error for error in second.records[0].errors)


def test_invalid_site_type_is_rejected(db_session, data_source, tmp_path):
    feature = _valid_feature("bad-type", site_type="not_a_real_type")
    file_path = _write_geojson(tmp_path, "bad_type.geojson", [feature])

    report = run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=True)

    assert report.rejected_records == 1
    assert any("invalid site_type" in error for error in report.records[0].errors)


def test_transaction_rolls_back_on_write_failure(db_session, data_source, tmp_path, monkeypatch):
    slug = f"rollback-{uuid.uuid4().hex[:8]}"
    file_path = _write_geojson(tmp_path, "rollback.geojson", [_valid_feature(slug)])

    def _boom():
        raise RuntimeError("simulated database failure")

    monkeypatch.setattr(db_session, "commit", _boom)

    with pytest.raises(RuntimeError, match="simulated database failure"):
        run_import(db_session, file_path=file_path, source_id=data_source.id, dry_run=False)

    db_session.rollback()
    monkeypatch.undo()

    assert db_session.scalar(select(MonitoringSite).where(MonitoringSite.slug == slug)) is None
    assert (
        db_session.scalar(select(ImportBatch).where(ImportBatch.data_source_id == data_source.id))
        is None
    )


def test_provenance_api_lists_sources_and_site_links(client, db_session, data_source):
    slug = f"provenance-api-{uuid.uuid4().hex[:8]}"
    from geoalchemy2.shape import from_shape
    from shapely.geometry import Point

    from app.models.monitoring_site import DataQuality, OperationalStatus, SiteType

    site = MonitoringSite(
        name="Provenance API Test Site",
        slug=slug,
        site_type=SiteType.LAKE,
        operational_status=OperationalStatus.ACTIVE,
        marz="Synthetic Marz",
        location=from_shape(Point(44.6, 40.1), srid=4326),
        data_quality=DataQuality.PROVISIONAL,
    )
    db_session.add(site)
    db_session.flush()
    link = MonitoringSiteSource(
        monitoring_site_id=site.id,
        data_source_id=data_source.id,
        evidence_url="https://example.org/evidence",
    )
    db_session.add(link)
    db_session.commit()

    try:
        list_response = client.get("/v1/sources")
        assert list_response.status_code == 200
        source_ids = {s["id"] for s in list_response.json()["sources"]}
        assert str(data_source.id) in source_ids

        get_response = client.get(f"/v1/sources/{data_source.id}")
        assert get_response.status_code == 200
        assert get_response.json()["name"] == data_source.name

        missing_response = client.get(f"/v1/sources/{uuid.uuid4()}")
        assert missing_response.status_code == 404

        site_sources_response = client.get(f"/v1/sites/{site.id}/sources")
        assert site_sources_response.status_code == 200
        body = site_sources_response.json()
        assert body["monitoring_site_id"] == str(site.id)
        assert len(body["sources"]) == 1
        assert body["sources"][0]["data_source"]["id"] == str(data_source.id)
        assert body["sources"][0]["evidence_url"] == "https://example.org/evidence"
    finally:
        db_session.execute(
            delete(MonitoringSiteSource).where(MonitoringSiteSource.monitoring_site_id == site.id)
        )
        db_session.execute(delete(MonitoringSite).where(MonitoringSite.id == site.id))
        db_session.commit()
