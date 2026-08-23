from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.repositories.provenance import ProvenanceRepository
from app.repositories.quality_assessment import QualityAssessmentRepository
from app.repositories.satellite import SatelliteSceneRepository
from app.repositories.spectral_comparison import SpectralComparisonRepository


def get_app_settings() -> Settings:
    return get_settings()


def get_monitoring_site_repository(
    db: Session = Depends(get_db),
) -> MonitoringSiteRepository:
    return MonitoringSiteRepository(db)


def get_provenance_repository(
    db: Session = Depends(get_db),
) -> ProvenanceRepository:
    return ProvenanceRepository(db)


def get_satellite_scene_repository(
    db: Session = Depends(get_db),
) -> SatelliteSceneRepository:
    return SatelliteSceneRepository(db)


def get_quality_assessment_repository(
    db: Session = Depends(get_db),
) -> QualityAssessmentRepository:
    return QualityAssessmentRepository(db)


def get_spectral_comparison_repository(
    db: Session = Depends(get_db),
) -> SpectralComparisonRepository:
    return SpectralComparisonRepository(db)
