import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_monitoring_site_repository, get_satellite_scene_repository
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.repositories.satellite import SatelliteSceneRepository
from app.schemas.satellite import (
    SatelliteSceneList,
    SatelliteSceneRead,
    SceneDiscoveryRunList,
)
from app.services.satellite import to_discovery_run_list, to_scene_list, to_scene_read

router = APIRouter(tags=["scenes"])


@router.get("/v1/sites/{site_id}/scenes", response_model=SatelliteSceneList)
def list_site_scenes(
    site_id: uuid.UUID,
    collection: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    cloud_cover_max: float | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    site_repository: MonitoringSiteRepository = Depends(get_monitoring_site_repository),
    scene_repository: SatelliteSceneRepository = Depends(get_satellite_scene_repository),
) -> SatelliteSceneList:
    if site_repository.get_by_id(site_id) is None:
        raise HTTPException(status_code=404, detail="Monitoring site not found")

    scenes, total = scene_repository.list_for_site(
        site_id,
        collection=collection,
        date_from=date_from,
        date_to=date_to,
        cloud_cover_max=cloud_cover_max,
        limit=limit,
        offset=offset,
    )
    return to_scene_list(site_id, scenes, total=total, limit=limit, offset=offset)


@router.get("/v1/scenes/{scene_id}", response_model=SatelliteSceneRead)
def get_scene(
    scene_id: uuid.UUID,
    scene_repository: SatelliteSceneRepository = Depends(get_satellite_scene_repository),
) -> SatelliteSceneRead:
    scene = scene_repository.get_by_id(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Satellite scene not found")
    return to_scene_read(scene)


@router.get(
    "/v1/sites/{site_id}/scene-discovery-runs",
    response_model=SceneDiscoveryRunList,
)
def list_site_scene_discovery_runs(
    site_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    site_repository: MonitoringSiteRepository = Depends(get_monitoring_site_repository),
    scene_repository: SatelliteSceneRepository = Depends(get_satellite_scene_repository),
) -> SceneDiscoveryRunList:
    if site_repository.get_by_id(site_id) is None:
        raise HTTPException(status_code=404, detail="Monitoring site not found")

    runs, total = scene_repository.list_discovery_runs_for_site(site_id, limit=limit, offset=offset)
    return to_discovery_run_list(site_id, runs, total=total, limit=limit, offset=offset)
