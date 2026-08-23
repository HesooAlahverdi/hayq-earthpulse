"""ORM <-> API schema conversion for persisted spectral comparisons
(Milestone 5C-2). `SpectralComparisonArtifactRead` deliberately never
exposes a filesystem `relative_path` -- clients fetch artifact bytes only
through `GET /v1/spectral-artifacts/{artifact_id}/content`, which resolves
and validates the stored path server-side (see
app/services/spectral/artifact_paths.py). This keeps "serve only
registered artifacts" enforceable in one place, not something every
caller has to get right.
"""

import enum
import uuid
from typing import Any

from app.models.spectral_artifact import SpectralComparisonArtifact
from app.models.spectral_comparison import SpectralComparisonRun
from app.schemas.spectral_comparison import (
    SpectralComparisonArtifactList,
    SpectralComparisonArtifactRead,
    SpectralComparisonRunList,
    SpectralComparisonRunRead,
)


def _enum_value(value: Any) -> Any:
    return value.value if isinstance(value, enum.Enum) else value


def to_run_read(run: SpectralComparisonRun) -> SpectralComparisonRunRead:
    return SpectralComparisonRunRead(
        id=run.id,
        monitoring_site_id=run.monitoring_site_id,
        before_scene_id=run.before_scene_id,
        after_scene_id=run.after_scene_id,
        control_scene_id=run.control_scene_id,
        algorithm_name=run.algorithm_name,
        algorithm_version=run.algorithm_version,
        aoi_label=run.aoi_label,
        target_resolution_m=run.target_resolution_m,
        mask_definition=run.mask_definition,
        band_definitions=run.band_definitions,
        processing_parameters=run.processing_parameters,
        status=_enum_value(run.status),
        result_summary=run.result_summary,
        bytes_read=run.bytes_read,
        started_at=run.started_at,
        completed_at=run.completed_at,
        error_message=run.error_message,
    )


def to_run_list(site_id: uuid.UUID, runs: list[SpectralComparisonRun]) -> SpectralComparisonRunList:
    return SpectralComparisonRunList(
        monitoring_site_id=site_id, runs=[to_run_read(r) for r in runs]
    )


def to_artifact_read(artifact: SpectralComparisonArtifact) -> SpectralComparisonArtifactRead:
    return SpectralComparisonArtifactRead(
        id=artifact.id,
        comparison_run_id=artifact.comparison_run_id,
        artifact_type=artifact.artifact_type,
        media_type=artifact.media_type,
        sha256=artifact.sha256,
        width=artifact.width,
        height=artifact.height,
        file_size_bytes=artifact.file_size_bytes,
        created_at=artifact.created_at,
    )


def to_artifact_list(
    run_id: uuid.UUID, artifacts: list[SpectralComparisonArtifact]
) -> SpectralComparisonArtifactList:
    return SpectralComparisonArtifactList(
        comparison_run_id=run_id, artifacts=[to_artifact_read(a) for a in artifacts]
    )
