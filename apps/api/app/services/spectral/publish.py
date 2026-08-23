"""Persists and publishes exactly one reviewed exploratory spectral
comparison (Milestone 5C-2).

This is a two-step, human-review-gated publication, not an automated
pipeline: (1) a dry run reproduces the comparison and is compared against
a set of pre-approved, human-reviewed figures (`ExpectedComparisonValues`)
-- any drift beyond `DETERMINISM_TOLERANCE` stops here, before anything is
persisted; (2) only if that reproduction matches does a real run persist
`spectral_comparison_runs` and copy its generated previews into a durable
directory under `Settings.derived_data_root`, registering one
`spectral_comparison_artifacts` row per file. Both the run row and the
artifact rows are get-or-create on their unique constraints, so running
this twice never creates a second run or duplicate artifacts/files.
"""

from __future__ import annotations

import hashlib
import shutil
import struct
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.monitoring_site import MonitoringSite
from app.models.spectral_artifact import SpectralComparisonArtifact
from app.services.spectral.artifact_paths import build_relative_path, resolve_artifact_path
from app.services.spectral.comparison import (
    RangeSourceFactory,
    SignFn,
    SpectralComparisonError,
    SpectralComparisonReport,
    run_spectral_comparison,
)
from app.services.stac.base import StacClient

DETERMINISM_TOLERANCE = 1e-6
ARTIFACT_MEDIA_TYPE = "image/png"


@dataclass(frozen=True)
class ExpectedComparisonValues:
    """The human-reviewed, approved figures a fresh run must reproduce
    before this module will persist anything -- comparing against these
    (not just "did it run without error") is what makes this a *reviewed*
    publication, not merely an automated one.
    """

    square_grid_pixel_count: int
    circular_aoi_pixel_count: int
    intersection_valid_pixel_count: int
    aoi_pixel_inclusion_rule: str
    resolution_m: float
    target_crs: str
    before_relative_orbit: int
    after_relative_orbit: int
    # index name -> (approved before median, approved after median)
    index_medians: dict[str, tuple[float, float]]


@dataclass(frozen=True)
class ValueMismatch:
    field: str
    expected: Any
    actual: Any

    def to_dict(self) -> dict[str, Any]:
        return {"field": self.field, "expected": self.expected, "actual": self.actual}


def _check(
    mismatches: list[ValueMismatch],
    field: str,
    expected_value: Any,
    actual_value: Any,
    *,
    numeric: bool = False,
) -> None:
    if numeric:
        if actual_value is None or abs(actual_value - expected_value) > DETERMINISM_TOLERANCE:
            mismatches.append(ValueMismatch(field, expected_value, actual_value))
    elif actual_value != expected_value:
        mismatches.append(ValueMismatch(field, expected_value, actual_value))


def validate_against_expected(
    report: SpectralComparisonReport, expected: ExpectedComparisonValues
) -> list[ValueMismatch]:
    """Compares a completed report's full-precision stored values against
    the approved figures. Returns an empty list if everything is within
    `DETERMINISM_TOLERANCE`; never mutates or clips the report's values.
    """
    mismatches: list[ValueMismatch] = []
    stats = report.valid_pixel_stats

    _check(
        mismatches,
        "square_grid_pixel_count",
        expected.square_grid_pixel_count,
        stats.get("square_grid_pixel_count"),
    )
    _check(
        mismatches,
        "circular_aoi_pixel_count",
        expected.circular_aoi_pixel_count,
        stats.get("circular_aoi_pixel_count"),
    )
    _check(
        mismatches,
        "intersection_valid_count",
        expected.intersection_valid_pixel_count,
        stats.get("intersection_valid_count"),
    )
    _check(
        mismatches,
        "aoi_pixel_inclusion_rule",
        expected.aoi_pixel_inclusion_rule,
        report.processing_parameters.get("aoi_pixel_inclusion_rule"),
    )
    _check(
        mismatches, "resolution_m", expected.resolution_m, report.target_resolution_m, numeric=True
    )
    actual_crs = report.processing_parameters.get("target_crs")
    _check(mismatches, "target_crs", expected.target_crs, actual_crs)

    for index_name, (expected_before, expected_after) in expected.index_medians.items():
        matching = next((ic for ic in report.index_comparisons if ic["name"] == index_name), None)
        if matching is None:
            mismatches.append(ValueMismatch(f"{index_name}.presence", "present", "missing"))
            continue
        _check(
            mismatches,
            f"{index_name}.before.median",
            expected_before,
            matching["before"]["median"],
            numeric=True,
        )
        _check(
            mismatches,
            f"{index_name}.after.median",
            expected_after,
            matching["after"]["median"],
            numeric=True,
        )

    return mismatches


@dataclass(frozen=True)
class PublishedArtifact:
    id: str
    artifact_type: str
    relative_path: str
    media_type: str
    sha256: str
    width: int
    height: int
    file_size_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "artifact_type": self.artifact_type,
            "relative_path": self.relative_path,
            "media_type": self.media_type,
            "sha256": self.sha256,
            "width": self.width,
            "height": self.height,
            "file_size_bytes": self.file_size_bytes,
        }


@dataclass(frozen=True)
class PublishResult:
    persisted: bool
    comparison_run_id: str | None
    validation_mismatches: list[ValueMismatch]
    dry_run_report: dict[str, Any]
    real_run_report: dict[str, Any] | None
    artifacts: list[PublishedArtifact]

    def to_dict(self) -> dict[str, Any]:
        return {
            "persisted": self.persisted,
            "comparison_run_id": self.comparison_run_id,
            "validation_mismatches": [m.to_dict() for m in self.validation_mismatches],
            "dry_run_report": self.dry_run_report,
            "real_run_report": self.real_run_report,
            "artifacts": [a.to_dict() for a in self.artifacts],
        }


def _read_png_dimensions(path: Path) -> tuple[int, int]:
    """Reads width/height straight from a PNG's IHDR chunk -- always the
    first chunk, at a fixed byte offset, right after the 8-byte PNG
    signature.
    """
    with path.open("rb") as f:
        header = f.read(24)
    if header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"{path} is not a valid PNG (missing/misplaced IHDR)")
    width, height = struct.unpack(">II", header[16:24])
    return width, height


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _get_or_create_artifact(
    session: Session,
    *,
    comparison_run_id: uuid.UUID,
    artifact_type: str,
    relative_path: str,
    media_type: str,
    sha256: str,
    width: int,
    height: int,
    file_size_bytes: int,
) -> SpectralComparisonArtifact:
    existing = session.scalar(
        select(SpectralComparisonArtifact).where(
            SpectralComparisonArtifact.comparison_run_id == comparison_run_id,
            SpectralComparisonArtifact.artifact_type == artifact_type,
        )
    )
    fields = dict(
        relative_path=relative_path,
        media_type=media_type,
        sha256=sha256,
        width=width,
        height=height,
        file_size_bytes=file_size_bytes,
    )
    if existing is not None:
        for key, value in fields.items():
            setattr(existing, key, value)
        return existing

    artifact = SpectralComparisonArtifact(
        comparison_run_id=comparison_run_id, artifact_type=artifact_type, **fields
    )
    session.add(artifact)
    return artifact


def publish_reviewed_comparison(
    session: Session,
    *,
    settings: Settings,
    site: MonitoringSite,
    before_item_id: str,
    after_item_id: str,
    buffer_km: float,
    resolution_m: float,
    expected: ExpectedComparisonValues,
    site_dir_name: str,
    pc_client: StacClient | None = None,
    sign_fn: SignFn | None = None,
    range_source_factory: RangeSourceFactory | None = None,
) -> PublishResult:
    # Step 1: reproduce (dry run, persists nothing) and validate against
    # the approved, human-reviewed figures. Any drift stops here.
    with tempfile.TemporaryDirectory(prefix="hayq_spectral_verify_") as verify_dir:
        dry_report = run_spectral_comparison(
            session,
            settings=settings,
            site=site,
            before_item_id=before_item_id,
            after_item_id=after_item_id,
            control_item_id=None,
            buffer_km=buffer_km,
            resolution_m=resolution_m,
            dry_run=True,
            output_dir=Path(verify_dir),
            pc_client=pc_client,
            sign_fn=sign_fn,
            range_source_factory=range_source_factory,
        )

    if dry_report.status != "completed":
        raise SpectralComparisonError(f"reproduction dry run failed: {dry_report.error_message}")

    mismatches = validate_against_expected(dry_report, expected)
    if mismatches:
        return PublishResult(
            persisted=False,
            comparison_run_id=None,
            validation_mismatches=mismatches,
            dry_run_report=dry_report.to_dict(),
            real_run_report=None,
            artifacts=[],
        )

    # Step 2: reproduction matched -- a real run persists the run row
    # (get-or-create on its own unique constraint, so a second execution
    # of this whole function updates the same row rather than duplicating
    # it) and its previews are copied into the durable derived-data
    # directory.
    with tempfile.TemporaryDirectory(prefix="hayq_spectral_publish_") as real_dir:
        real_report = run_spectral_comparison(
            session,
            settings=settings,
            site=site,
            before_item_id=before_item_id,
            after_item_id=after_item_id,
            control_item_id=None,
            buffer_km=buffer_km,
            resolution_m=resolution_m,
            dry_run=False,
            output_dir=Path(real_dir),
            pc_client=pc_client,
            sign_fn=sign_fn,
            range_source_factory=range_source_factory,
        )
        if real_report.status != "completed" or real_report.run_id is None:
            raise SpectralComparisonError(
                f"real (persisting) run failed: {real_report.error_message}"
            )

        # The real run's row is already committed at this point (get-or-
        # create + commit happens inside run_spectral_comparison). Given a
        # deterministic pipeline over immutable, already-catalogued
        # scenes, its own figures must agree with the just-validated dry
        # run; a mismatch here means the pipeline is non-deterministic --
        # a bug serious enough to raise loudly rather than silently trust.
        cross_check_mismatches = validate_against_expected(real_report, expected)
        if cross_check_mismatches:
            raise SpectralComparisonError(
                "the persisted real run's own figures disagree with the just-validated "
                f"dry run (non-deterministic pipeline?): {cross_check_mismatches}"
            )

        run_uuid = uuid.UUID(real_report.run_id)
        target_dir = resolve_artifact_path(
            settings.derived_data_root, build_relative_path(site_dir_name, real_report.run_id)
        )
        target_dir.mkdir(parents=True, exist_ok=True)

        published: list[PublishedArtifact] = []
        for artifact_type, source_path_str in real_report.preview_paths.items():
            source_path = Path(source_path_str)
            dest_path = target_dir / source_path.name
            shutil.copyfile(source_path, dest_path)

            width, height = _read_png_dimensions(dest_path)
            sha256 = _sha256_file(dest_path)
            file_size_bytes = dest_path.stat().st_size
            relative_path = build_relative_path(site_dir_name, real_report.run_id, source_path.name)

            row = _get_or_create_artifact(
                session,
                comparison_run_id=run_uuid,
                artifact_type=artifact_type,
                relative_path=relative_path,
                media_type=ARTIFACT_MEDIA_TYPE,
                sha256=sha256,
                width=width,
                height=height,
                file_size_bytes=file_size_bytes,
            )
            session.flush()
            published.append(
                PublishedArtifact(
                    id=str(row.id),
                    artifact_type=artifact_type,
                    relative_path=relative_path,
                    media_type=ARTIFACT_MEDIA_TYPE,
                    sha256=sha256,
                    width=width,
                    height=height,
                    file_size_bytes=file_size_bytes,
                )
            )

        session.commit()

    return PublishResult(
        persisted=True,
        comparison_run_id=real_report.run_id,
        validation_mismatches=[],
        dry_run_report=dry_report.to_dict(),
        real_run_report=real_report.to_dict(),
        artifacts=published,
    )
