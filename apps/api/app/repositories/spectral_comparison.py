import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.spectral_artifact import SpectralComparisonArtifact
from app.models.spectral_comparison import SpectralComparisonRun


class SpectralComparisonRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_site(self, site_id: uuid.UUID) -> list[SpectralComparisonRun]:
        stmt = (
            select(SpectralComparisonRun)
            .where(SpectralComparisonRun.monitoring_site_id == site_id)
            .order_by(SpectralComparisonRun.started_at.desc())
        )
        return list(self.session.scalars(stmt))

    def get_by_id(self, run_id: uuid.UUID) -> SpectralComparisonRun | None:
        return self.session.get(SpectralComparisonRun, run_id)

    def list_artifacts_for_run(self, run_id: uuid.UUID) -> list[SpectralComparisonArtifact]:
        stmt = (
            select(SpectralComparisonArtifact)
            .where(SpectralComparisonArtifact.comparison_run_id == run_id)
            .order_by(SpectralComparisonArtifact.artifact_type)
        )
        return list(self.session.scalars(stmt))

    def get_artifact_by_id(self, artifact_id: uuid.UUID) -> SpectralComparisonArtifact | None:
        return self.session.get(SpectralComparisonArtifact, artifact_id)
