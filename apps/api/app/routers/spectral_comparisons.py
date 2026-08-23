"""Read-only API for persisted exploratory spectral comparisons
(Milestone 5C-2). Every response is descriptive statistics and derived
preview metadata only -- never an environmental, pollution, stability,
leakage, or safety conclusion. See docs/spectral-comparison.md.

The artifact-content endpoint is the *only* place a stored `relative_path`
is ever resolved to a real file: it always goes through
`app.services.spectral.artifact_paths.resolve_artifact_path`, which
rejects any path that would resolve outside the configured derived-data
root, and it only ever serves a file that has a matching
`spectral_comparison_artifacts` row -- an arbitrary path can never be
requested directly.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.deps import (
    get_app_settings,
    get_monitoring_site_repository,
    get_spectral_comparison_repository,
)
from app.core.config import Settings
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.repositories.spectral_comparison import SpectralComparisonRepository
from app.schemas.spectral_comparison import (
    SpectralComparisonArtifactList,
    SpectralComparisonRunList,
    SpectralComparisonRunRead,
)
from app.services.spectral.artifact_paths import PathTraversalError, resolve_artifact_path
from app.services.spectral_comparison_api import to_artifact_list, to_run_list, to_run_read

router = APIRouter(tags=["spectral-comparisons"])

# Artifacts are content-addressed by checksum and never mutated in place
# except by a full, deterministic re-run that reproduces byte-identical
# output -- safe to cache aggressively.
ARTIFACT_CACHE_CONTROL = "public, max-age=31536000, immutable"


@router.get("/v1/sites/{site_id}/spectral-comparisons", response_model=SpectralComparisonRunList)
def list_site_spectral_comparisons(
    site_id: uuid.UUID,
    site_repository: MonitoringSiteRepository = Depends(get_monitoring_site_repository),
    comparison_repository: SpectralComparisonRepository = Depends(
        get_spectral_comparison_repository
    ),
) -> SpectralComparisonRunList:
    if site_repository.get_by_id(site_id) is None:
        raise HTTPException(status_code=404, detail="Monitoring site not found")
    return to_run_list(site_id, comparison_repository.list_for_site(site_id))


@router.get("/v1/spectral-comparisons/{run_id}", response_model=SpectralComparisonRunRead)
def get_spectral_comparison(
    run_id: uuid.UUID,
    comparison_repository: SpectralComparisonRepository = Depends(
        get_spectral_comparison_repository
    ),
) -> SpectralComparisonRunRead:
    run = comparison_repository.get_by_id(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Spectral comparison run not found")
    return to_run_read(run)


@router.get(
    "/v1/spectral-comparisons/{run_id}/artifacts", response_model=SpectralComparisonArtifactList
)
def list_spectral_comparison_artifacts(
    run_id: uuid.UUID,
    comparison_repository: SpectralComparisonRepository = Depends(
        get_spectral_comparison_repository
    ),
) -> SpectralComparisonArtifactList:
    if comparison_repository.get_by_id(run_id) is None:
        raise HTTPException(status_code=404, detail="Spectral comparison run not found")
    return to_artifact_list(run_id, comparison_repository.list_artifacts_for_run(run_id))


@router.get("/v1/spectral-artifacts/{artifact_id}/content")
def get_spectral_artifact_content(
    artifact_id: uuid.UUID,
    comparison_repository: SpectralComparisonRepository = Depends(
        get_spectral_comparison_repository
    ),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    artifact = comparison_repository.get_artifact_by_id(artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Spectral artifact not found")

    try:
        path = resolve_artifact_path(settings.derived_data_root, artifact.relative_path)
    except PathTraversalError as exc:
        # A registered row whose stored path doesn't resolve safely is a
        # server-side data-integrity problem, not a client error -- never
        # serve it, but don't leak the raw path/reason to the client either.
        raise HTTPException(status_code=500, detail="Artifact path could not be resolved") from exc

    if not path.is_file():
        raise HTTPException(status_code=404, detail="Artifact file not found on disk")

    content = path.read_bytes()
    return Response(
        content=content,
        media_type=artifact.media_type,
        headers={"Cache-Control": ARTIFACT_CACHE_CONTROL},
    )
