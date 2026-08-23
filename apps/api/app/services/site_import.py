from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.geography import is_valid_wgs84, is_within_armenia_bounds
from app.models.monitoring_site import DataQuality, MonitoringSite, OperationalStatus, SiteType
from app.models.provenance import DataSource, ImportBatch, ImportBatchStatus, MonitoringSiteSource

RecordStatus = Literal["accepted", "rejected"]
# "imported" is only ever reported for a real (non-dry-run) write that
# actually committed rows. A dry run reports "validated" or "rejected" --
# never "imported" -- since it makes zero persistent writes.
BatchStatus = Literal["pending", "validated", "imported", "rejected"]
ImportMode = Literal["dry_run", "real_run"]

_SITE_TYPE_VALUES = {member.value for member in SiteType}
_OPERATIONAL_STATUS_VALUES = {member.value for member in OperationalStatus}
_DATA_QUALITY_VALUES = {member.value for member in DataQuality}


@dataclass
class RecordResult:
    index: int
    slug: str | None
    status: RecordStatus
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ImportReport:
    file: str
    checksum: str
    source_id: str
    dry_run: bool
    mode: ImportMode
    persisted: bool
    batch_status: BatchStatus
    batch_errors: list[str]
    total_records: int
    accepted_records: int
    rejected_records: int
    records: list[RecordResult]
    import_batch_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "checksum": self.checksum,
            "source_id": self.source_id,
            "dry_run": self.dry_run,
            "mode": self.mode,
            "persisted": self.persisted,
            "batch_status": self.batch_status,
            "batch_errors": self.batch_errors,
            "total_records": self.total_records,
            "accepted_records": self.accepted_records,
            "rejected_records": self.rejected_records,
            "import_batch_id": self.import_batch_id,
            "records": [
                {
                    "index": record.index,
                    "slug": record.slug,
                    "status": record.status,
                    "errors": record.errors,
                    "warnings": record.warnings,
                }
                for record in self.records
            ],
        }


def compute_checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_feature_collection_structure(payload: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["root of the GeoJSON document must be an object"]
    if payload.get("type") != "FeatureCollection":
        errors.append("GeoJSON type must be 'FeatureCollection'")
    features = payload.get("features")
    if not isinstance(features, list):
        errors.append("'features' must be an array")
    return errors


def _validate_and_build_feature(
    feature: Any,
    index: int,
    existing_slugs: set[str],
    seen_slugs: set[str],
) -> tuple[RecordResult, MonitoringSite | None]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(feature, dict) or feature.get("type") != "Feature":
        errors.append("not a valid GeoJSON Feature (type must be 'Feature')")
        return RecordResult(index, None, "rejected", errors, warnings), None

    properties = feature.get("properties")
    if not isinstance(properties, dict):
        errors.append("'properties' must be an object")
        properties = {}

    geometry = feature.get("geometry")
    lon: float | None = None
    lat: float | None = None
    if not isinstance(geometry, dict) or geometry.get("type") != "Point":
        errors.append("geometry must be a GeoJSON Point (WGS84 longitude/latitude)")
    else:
        coords = geometry.get("coordinates")
        if not (
            isinstance(coords, list | tuple)
            and len(coords) >= 2
            and all(isinstance(c, int | float) and not isinstance(c, bool) for c in coords[:2])
        ):
            errors.append("geometry.coordinates must be [longitude, latitude] numbers")
        else:
            lon, lat = float(coords[0]), float(coords[1])
            if not is_valid_wgs84(lon, lat):
                errors.append(
                    f"coordinates out of valid WGS84 range: [{lon}, {lat}] "
                    "(longitude must be -180..180, latitude -90..90)"
                )
                lon = lat = None
            elif not is_within_armenia_bounds(lon, lat):
                warnings.append(
                    f"coordinates [{lon}, {lat}] fall outside Armenia's approximate bounding box"
                )

    name = properties.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append("missing required property: name")

    slug = properties.get("slug")
    if not isinstance(slug, str) or not slug.strip():
        errors.append("missing required property: slug")
        slug = None
    else:
        slug = slug.strip()
        if slug in existing_slugs:
            errors.append(f"slug '{slug}' already exists in the database")
        elif slug in seen_slugs:
            errors.append(f"duplicate slug '{slug}' within this import batch")

    marz = properties.get("marz")
    if not isinstance(marz, str) or not marz.strip():
        errors.append("missing required property: marz")

    site_type_raw = properties.get("site_type")
    site_type: SiteType | None = None
    if site_type_raw not in _SITE_TYPE_VALUES:
        errors.append(f"invalid site_type: {site_type_raw!r}")
    else:
        site_type = SiteType(site_type_raw)

    operational_status_raw = properties.get("operational_status", OperationalStatus.UNKNOWN.value)
    operational_status: OperationalStatus | None = None
    if operational_status_raw not in _OPERATIONAL_STATUS_VALUES:
        errors.append(f"invalid operational_status: {operational_status_raw!r}")
    else:
        operational_status = OperationalStatus(operational_status_raw)

    data_quality_raw = properties.get("data_quality", DataQuality.PROVISIONAL.value)
    data_quality: DataQuality | None = None
    if data_quality_raw not in _DATA_QUALITY_VALUES:
        errors.append(f"invalid data_quality: {data_quality_raw!r}")
    else:
        data_quality = DataQuality(data_quality_raw)

    if errors:
        return RecordResult(index, slug, "rejected", errors, warnings), None

    assert lon is not None and lat is not None
    assert site_type is not None and operational_status is not None and data_quality is not None
    assert isinstance(name, str) and isinstance(slug, str) and isinstance(marz, str)

    municipality = properties.get("municipality")
    site = MonitoringSite(
        name=name.strip(),
        slug=slug,
        site_type=site_type,
        operational_status=operational_status,
        marz=marz.strip(),
        municipality=municipality.strip() if isinstance(municipality, str) else None,
        location=from_shape(Point(lon, lat), srid=4326),
        source_name=properties.get("source_name")
        if isinstance(properties.get("source_name"), str)
        else None,
        source_url=properties.get("source_url")
        if isinstance(properties.get("source_url"), str)
        else None,
        data_quality=data_quality,
        is_demo=bool(properties.get("is_demo", False)),
    )
    return RecordResult(index, slug, "accepted", errors, warnings), site


def run_import(
    session: Session,
    *,
    file_path: Path,
    source_id: uuid.UUID,
    dry_run: bool,
) -> ImportReport:
    mode: ImportMode = "dry_run" if dry_run else "real_run"

    raw_bytes = file_path.read_bytes()
    checksum = compute_checksum(raw_bytes)
    batch_errors: list[str] = []

    data_source = session.get(DataSource, source_id)
    if data_source is None:
        batch_errors.append(
            f"no data source found for --source-id {source_id} "
            "(missing source information: register a data_sources row first)"
        )

    duplicate_batch = session.scalar(
        select(ImportBatch).where(
            ImportBatch.checksum == checksum,
            ImportBatch.status == ImportBatchStatus.IMPORTED,
        )
    )
    if duplicate_batch is not None:
        batch_errors.append(
            f"a file with checksum {checksum} was already imported "
            f"(import_batches.id={duplicate_batch.id}); refusing duplicate import"
        )

    payload: Any = None
    try:
        payload = json.loads(raw_bytes)
    except json.JSONDecodeError as exc:
        batch_errors.append(f"invalid JSON: {exc}")

    if payload is not None:
        batch_errors.extend(_validate_feature_collection_structure(payload))

    if batch_errors:
        # Batch-level rejection: dry runs never persist anything here; a
        # real run persists an audit-trail "rejected" batch row, but only
        # when there's a valid data_source to attribute it to.
        persisted = False
        report = ImportReport(
            file=str(file_path),
            checksum=checksum,
            source_id=str(source_id),
            dry_run=dry_run,
            mode=mode,
            persisted=persisted,
            batch_status="rejected",
            batch_errors=batch_errors,
            total_records=0,
            accepted_records=0,
            rejected_records=0,
            records=[],
        )
        if not dry_run and data_source is not None:
            _persist_batch_record(
                session, data_source_id=source_id, file_path=file_path, report=report
            )
            report.persisted = True
        return report

    existing_slugs = set(session.scalars(select(MonitoringSite.slug)))
    seen_slugs: set[str] = set()
    records: list[RecordResult] = []
    accepted_sites: list[MonitoringSite] = []

    for index, feature in enumerate(payload["features"]):
        result, site = _validate_and_build_feature(feature, index, existing_slugs, seen_slugs)
        records.append(result)
        if result.status == "accepted" and site is not None:
            assert result.slug is not None
            seen_slugs.add(result.slug)
            if site.source_name is None:
                site.source_name = data_source.name
            if site.source_url is None:
                site.source_url = data_source.source_url
            accepted_sites.append(site)

    accepted_count = len(accepted_sites)
    rejected_count = len(records) - accepted_count

    if accepted_count == 0:
        batch_status: BatchStatus = "rejected"
    elif dry_run:
        batch_status = "validated"
    else:
        batch_status = "imported"

    report = ImportReport(
        file=str(file_path),
        checksum=checksum,
        source_id=str(source_id),
        dry_run=dry_run,
        mode=mode,
        persisted=False,
        batch_status=batch_status,
        batch_errors=[],
        total_records=len(records),
        accepted_records=accepted_count,
        rejected_records=rejected_count,
        records=records,
    )

    if dry_run:
        # A dry run -- successful or not -- never writes an import_batches
        # row, a monitoring_sites row, or a monitoring_site_sources row.
        return report

    try:
        batch = ImportBatch(
            data_source_id=source_id,
            filename=file_path.name,
            checksum=checksum,
            status=ImportBatchStatus(batch_status),
            total_records=len(records),
            accepted_records=accepted_count,
            rejected_records=rejected_count,
            validation_report=report.to_dict(),
            completed_at=datetime.now(UTC),
        )
        session.add(batch)

        for site in accepted_sites:
            session.add(site)
            session.flush()
            session.add(
                MonitoringSiteSource(
                    monitoring_site_id=site.id,
                    data_source_id=source_id,
                )
            )

        session.commit()
    except Exception:
        session.rollback()
        raise

    report.import_batch_id = str(batch.id)
    report.persisted = True
    return report


def _persist_batch_record(
    session: Session,
    *,
    data_source_id: uuid.UUID,
    file_path: Path,
    report: ImportReport,
) -> None:
    """Records a batch-level rejection (bad structure, duplicate checksum)
    so every import attempt stays auditable, even ones that never reach
    per-record validation. Only called when the source itself is valid --
    an unknown source_id has nothing to attribute the batch row to. Never
    called for a dry run.
    """
    batch = ImportBatch(
        data_source_id=data_source_id,
        filename=file_path.name,
        checksum=report.checksum,
        status=ImportBatchStatus.REJECTED,
        total_records=0,
        accepted_records=0,
        rejected_records=0,
        validation_report=report.to_dict(),
        completed_at=datetime.now(UTC),
    )
    session.add(batch)
    session.commit()
    report.import_batch_id = str(batch.id)
