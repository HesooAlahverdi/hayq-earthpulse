import uuid
from datetime import datetime

from pydantic import BaseModel


class SpectralComparisonRunRead(BaseModel):
    id: uuid.UUID
    monitoring_site_id: uuid.UUID
    before_scene_id: uuid.UUID
    after_scene_id: uuid.UUID
    control_scene_id: uuid.UUID | None
    algorithm_name: str
    algorithm_version: str
    aoi_label: str
    target_resolution_m: int
    mask_definition: dict
    band_definitions: dict
    processing_parameters: dict
    status: str
    # Full descriptive statistics, differences, and robust effect sizes
    # per index -- descriptive statistics only, never an environmental,
    # pollution, stability, leakage, or safety conclusion. See
    # docs/spectral-comparison.md.
    result_summary: dict
    bytes_read: int
    started_at: datetime
    completed_at: datetime | None
    error_message: str | None


class SpectralComparisonRunList(BaseModel):
    monitoring_site_id: uuid.UUID
    runs: list[SpectralComparisonRunRead]


class SpectralComparisonArtifactRead(BaseModel):
    id: uuid.UUID
    comparison_run_id: uuid.UUID
    artifact_type: str
    media_type: str
    sha256: str
    width: int
    height: int
    file_size_bytes: int
    created_at: datetime


class SpectralComparisonArtifactList(BaseModel):
    comparison_run_id: uuid.UUID
    artifacts: list[SpectralComparisonArtifactRead]
