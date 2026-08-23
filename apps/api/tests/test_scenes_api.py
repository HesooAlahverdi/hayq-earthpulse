import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.deps import get_monitoring_site_repository, get_satellite_scene_repository
from app.main import app
from app.models.monitoring_site import DataQuality, MonitoringSite, OperationalStatus, SiteType
from app.models.satellite import (
    SatelliteScene,
    SceneDiscoveryRun,
    SceneDiscoveryStatus,
    SiteSceneLink,
    StacProvider,
)


class FakeMonitoringSiteRepository:
    def __init__(self, sites: list[MonitoringSite]) -> None:
        self._sites = {site.id: site for site in sites}

    def get_by_id(self, site_id: uuid.UUID) -> MonitoringSite | None:
        return self._sites.get(site_id)


class FakeSatelliteSceneRepository:
    def __init__(
        self,
        scenes: list[SatelliteScene] | None = None,
        runs: list[SceneDiscoveryRun] | None = None,
        links: dict[uuid.UUID, SiteSceneLink] | None = None,
    ) -> None:
        self._scenes = scenes or []
        self._by_id = {scene.id: scene for scene in self._scenes}
        self._runs = runs or []
        links = links or {}
        # Mirrors production reality: every scene has exactly one link per
        # site, and suitable_for_analysis defaults to null unless a test
        # overrides it.
        self._links = {
            scene.id: links.get(
                scene.id,
                SiteSceneLink(satellite_scene_id=scene.id, suitable_for_analysis=None),
            )
            for scene in self._scenes
        }

    def get_by_id(self, scene_id: uuid.UUID) -> SatelliteScene | None:
        return self._by_id.get(scene_id)

    def list_for_site(
        self,
        site_id,
        *,
        collection=None,
        date_from=None,
        date_to=None,
        cloud_cover_max=None,
        limit=50,
        offset=0,
    ):
        filtered = list(self._scenes)
        if collection is not None:
            filtered = [s for s in filtered if s.collection == collection]
        if cloud_cover_max is not None:
            filtered = [
                s
                for s in filtered
                if s.cloud_cover is not None and s.cloud_cover <= cloud_cover_max
            ]
        if date_from is not None:
            filtered = [s for s in filtered if s.acquisition_datetime.date() >= date_from]
        if date_to is not None:
            filtered = [s for s in filtered if s.acquisition_datetime.date() <= date_to]
        filtered.sort(key=lambda s: s.acquisition_datetime, reverse=True)
        total = len(filtered)
        page = filtered[offset : offset + limit]
        return [(scene, self._links[scene.id]) for scene in page], total

    def list_discovery_runs_for_site(self, site_id, *, limit=50, offset=0):
        runs = sorted(self._runs, key=lambda r: r.started_at, reverse=True)
        total = len(runs)
        return runs[offset : offset + limit], total


def _make_site(**overrides) -> MonitoringSite:
    defaults: dict = {
        "id": uuid.uuid4(),
        "name": "Scenes API Test Site",
        "slug": "scenes-api-test-site",
        "site_type": SiteType.TAILINGS_FACILITY,
        "operational_status": OperationalStatus.ACTIVE,
        "marz": "Syunik",
        "data_quality": DataQuality.PROVISIONAL,
    }
    defaults.update(overrides)
    return MonitoringSite(**defaults)


def _make_scene(**overrides) -> SatelliteScene:
    defaults: dict = {
        "id": uuid.uuid4(),
        "provider": StacProvider.COPERNICUS,
        "collection": "sentinel-2-l2a",
        "external_item_id": f"item-{uuid.uuid4().hex[:8]}",
        "platform": "sentinel-2a",
        "constellation": "sentinel-2",
        "acquisition_datetime": datetime(2026, 8, 10, tzinfo=UTC),
        "bbox": [46.35, 39.10, 46.57, 39.32],
        "cloud_cover": 12.4,
        "orbit_direction": "descending",
        "relative_orbit": 92,
        "processing_level": "L2A",
        "asset_metadata": {"B04": {"href": "https://example.test/B04.jp2"}},
        "source_url": "https://example.test/items/1",
        "raw_stac_item": {"id": "item-1"},
        "discovered_at": datetime(2026, 8, 11, tzinfo=UTC),
        "checksum": "a" * 64,
    }
    defaults.update(overrides)
    return SatelliteScene(**defaults)


def _make_run(**overrides) -> SceneDiscoveryRun:
    defaults: dict = {
        "id": uuid.uuid4(),
        "monitoring_site_id": uuid.uuid4(),
        "provider": StacProvider.COPERNICUS,
        "collection": "sentinel-2-l2a",
        "date_from": datetime(2026, 8, 1, tzinfo=UTC).date(),
        "date_to": datetime(2026, 8, 20, tzinfo=UTC).date(),
        "search_geometry": {"type": "Polygon", "coordinates": []},
        "filters": {"buffer_km": 5, "cloud_cover_max": 30},
        "status": SceneDiscoveryStatus.COMPLETED,
        "items_found": 2,
        "items_stored": 2,
        "error_message": None,
        "started_at": datetime(2026, 8, 22, tzinfo=UTC),
        "completed_at": datetime(2026, 8, 22, tzinfo=UTC),
    }
    defaults.update(overrides)
    return SceneDiscoveryRun(**defaults)


def _override(sites, scenes=None, runs=None, links=None) -> None:
    app.dependency_overrides[get_monitoring_site_repository] = (
        lambda: FakeMonitoringSiteRepository(sites)
    )
    app.dependency_overrides[get_satellite_scene_repository] = (
        lambda: FakeSatelliteSceneRepository(scenes, runs, links)
    )


def _client() -> TestClient:
    return TestClient(app)


def teardown_function() -> None:
    app.dependency_overrides.clear()


def test_list_site_scenes_not_found_site():
    _override([])
    response = _client().get(f"/v1/sites/{uuid.uuid4()}/scenes")
    assert response.status_code == 404


def test_list_site_scenes_returns_scenes():
    site = _make_site()
    scene = _make_scene()
    _override([site], scenes=[scene])

    response = _client().get(f"/v1/sites/{site.id}/scenes")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["limit"] == 50
    assert body["offset"] == 0
    assert len(body["scenes"]) == 1
    assert body["scenes"][0]["provider"] == "copernicus"
    assert body["scenes"][0]["external_item_id"] == scene.external_item_id
    assert body["scenes"][0]["asset_names"] == ["B04"]


def test_list_site_scenes_filters_by_collection():
    site = _make_site()
    matching = _make_scene(collection="sentinel-2-l2a")
    other = _make_scene(collection="sentinel-1-grd")
    _override([site], scenes=[matching, other])

    response = _client().get(f"/v1/sites/{site.id}/scenes", params={"collection": "sentinel-1-grd"})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["scenes"][0]["collection"] == "sentinel-1-grd"


def test_list_site_scenes_filters_by_cloud_cover_max():
    site = _make_site()
    clear = _make_scene(cloud_cover=5.0)
    cloudy = _make_scene(cloud_cover=80.0)
    _override([site], scenes=[clear, cloudy])

    response = _client().get(f"/v1/sites/{site.id}/scenes", params={"cloud_cover_max": 30})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["scenes"][0]["cloud_cover"] == 5.0


def test_list_site_scenes_pagination():
    site = _make_site()
    scenes = [
        _make_scene(acquisition_datetime=datetime(2026, 8, day, tzinfo=UTC)) for day in range(1, 6)
    ]
    _override([site], scenes=scenes)

    response = _client().get(f"/v1/sites/{site.id}/scenes", params={"limit": 2, "offset": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 5
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert len(body["scenes"]) == 2
    # Sorted newest-first: offset 1 skips Aug 5, so Aug 4 and Aug 3 follow.
    assert body["scenes"][0]["acquisition_datetime"].startswith("2026-08-04")
    assert body["scenes"][1]["acquisition_datetime"].startswith("2026-08-03")


def test_list_site_scenes_reports_suitable_for_analysis_as_null():
    site = _make_site()
    scene = _make_scene()
    _override([site], scenes=[scene])

    response = _client().get(f"/v1/sites/{site.id}/scenes")

    assert response.status_code == 200
    assert response.json()["scenes"][0]["suitable_for_analysis"] is None


def test_get_scene_by_id():
    scene = _make_scene()
    _override([], scenes=[scene])

    response = _client().get(f"/v1/scenes/{scene.id}")

    assert response.status_code == 200
    assert response.json()["external_item_id"] == scene.external_item_id


def test_get_scene_not_found():
    _override([], scenes=[])
    response = _client().get(f"/v1/scenes/{uuid.uuid4()}")
    assert response.status_code == 404


def test_list_scene_discovery_runs_not_found_site():
    _override([])
    response = _client().get(f"/v1/sites/{uuid.uuid4()}/scene-discovery-runs")
    assert response.status_code == 404


def test_list_scene_discovery_runs_returns_runs():
    site = _make_site()
    run = _make_run(monitoring_site_id=site.id)
    _override([site], runs=[run])

    response = _client().get(f"/v1/sites/{site.id}/scene-discovery-runs")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["runs"][0]["status"] == "completed"
    assert body["runs"][0]["items_stored"] == 2
