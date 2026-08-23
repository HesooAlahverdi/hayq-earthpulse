import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_provenance_repository
from app.repositories.provenance import ProvenanceRepository
from app.schemas.provenance import DataSourceList, DataSourceRead
from app.services.provenance import to_data_source_read

router = APIRouter(prefix="/v1/sources", tags=["sources"])


@router.get("", response_model=DataSourceList)
def list_sources(
    repository: ProvenanceRepository = Depends(get_provenance_repository),
) -> DataSourceList:
    return DataSourceList(sources=[to_data_source_read(s) for s in repository.list_sources()])


@router.get("/{source_id}", response_model=DataSourceRead)
def get_source(
    source_id: uuid.UUID,
    repository: ProvenanceRepository = Depends(get_provenance_repository),
) -> DataSourceRead:
    source = repository.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Data source not found")
    return to_data_source_read(source)
