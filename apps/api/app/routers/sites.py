import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_monitoring_site_repository, get_provenance_repository
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.repositories.provenance import ProvenanceRepository
from app.schemas.monitoring_site import (
    MonitoringSiteFeature,
    MonitoringSiteFeatureCollection,
)
from app.schemas.provenance import MonitoringSiteSourceList
from app.services.monitoring_site import to_feature, to_feature_collection
from app.services.provenance import to_site_sources

router = APIRouter(prefix="/v1/sites", tags=["sites"])


@router.get("", response_model=MonitoringSiteFeatureCollection)
def list_sites(
    repository: MonitoringSiteRepository = Depends(get_monitoring_site_repository),
    provenance_repository: ProvenanceRepository = Depends(get_provenance_repository),
) -> MonitoringSiteFeatureCollection:
    sites = repository.list_all()
    summaries = provenance_repository.get_provenance_summaries([site.id for site in sites])
    return to_feature_collection(sites, summaries)


@router.get("/{site_id}", response_model=MonitoringSiteFeature)
def get_site(
    site_id: uuid.UUID,
    repository: MonitoringSiteRepository = Depends(get_monitoring_site_repository),
    provenance_repository: ProvenanceRepository = Depends(get_provenance_repository),
) -> MonitoringSiteFeature:
    site = repository.get_by_id(site_id)
    if site is None:
        raise HTTPException(status_code=404, detail="Monitoring site not found")
    summary = provenance_repository.get_provenance_summary(site_id)
    return to_feature(site, summary)


@router.get("/{site_id}/sources", response_model=MonitoringSiteSourceList)
def get_site_sources(
    site_id: uuid.UUID,
    repository: MonitoringSiteRepository = Depends(get_monitoring_site_repository),
    provenance_repository: ProvenanceRepository = Depends(get_provenance_repository),
) -> MonitoringSiteSourceList:
    if repository.get_by_id(site_id) is None:
        raise HTTPException(status_code=404, detail="Monitoring site not found")
    links = provenance_repository.list_site_sources(site_id)
    return to_site_sources(site_id, links)
