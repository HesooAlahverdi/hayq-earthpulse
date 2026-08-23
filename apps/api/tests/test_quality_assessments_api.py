import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.deps import (
    get_monitoring_site_repository,
    get_quality_assessment_repository,
    get_satellite_scene_repository,
)
from app.main import app
from app.models.monitoring_site import DataQuality, MonitoringSite, OperationalStatus, SiteType
from app.models.quality_assessment import QualityAssessmentStatus, SceneQualityAssessment
from app.models.satellite import SatelliteScene


class FakeMonitoringSiteRepository:
    def __init__(self, sites: list[MonitoringSite]) -> None:
        self._sites = {site.id: site for site in sites}

    def get_by_id(self, site_id: uuid.UUID) -> MonitoringSite | None:
        return self._sites.get(site_id)


class FakeQualityAssessmentRepository:
    def __init__(
        self,
        assessments: list[SceneQualityAssessment] | None = None,
        *,
        total_catalogued_scenes: int = 0,
        suitable_count: int = 0,
        latest_assessed_acquisition: datetime | None = None,
    ) -> None:
        self._assessments = assessments or []
        self._total_catalogued_scenes = total_catalogued_scenes
        self._suitable_count = suitable_count
        self._latest_assessed_acquisition = latest_assessed_acquisition

    def list_for_scene(self, scene_id: uuid.UUID) -> list[SceneQualityAssessment]:
        return [a for a in self._assessments if a.satellite_scene_id == scene_id]

    def list_for_site(self, site_id: uuid.UUID) -> list[SceneQualityAssessment]:
        return [a for a in self._assessments if a.monitoring_site_id == site_id]

    def count_total_scene_links(self, site_id: uuid.UUID) -> int:
        return self._total_catalogued_scenes

    def count_suitable_links(self, site_id: uuid.UUID) -> int:
        return self._suitable_count

    def get_latest_assessed_acquisition(self, site_id: uuid.UUID) -> datetime | None:
        return self._latest_assessed_acquisition


def _make_site(**overrides) -> MonitoringSite:
    defaults: dict = {
        "id": uuid.uuid4(),
        "name": "Quality API Test Site",
        "slug": "quality-api-test-site",
        "site_type": SiteType.TAILINGS_FACILITY,
        "operational_status": OperationalStatus.ACTIVE,
        "marz": "Syunik",
        "data_quality": DataQuality.PROVISIONAL,
    }
    defaults.update(overrides)
    return MonitoringSite(**defaults)


def _make_assessment(**overrides) -> SceneQualityAssessment:
    defaults: dict = {
        "id": uuid.uuid4(),
        "monitoring_site_id": uuid.uuid4(),
        "satellite_scene_id": uuid.uuid4(),
        "assessment_type": "sentinel2_scl_aoi_cloud_obstruction",
        "algorithm_name": "Sen2Cor Scene Classification (SCL)",
        "algorithm_version": "05.12",
        "aoi_label": "5.0km search AOI around site point (not a facility boundary)",
        "source_provider": "planetary_computer",
        "matched_provider_item_id": "S2B_MSIL2A_20260808T074609_R135_T38SPJ_20260808T094644",
        "match_method": "acquisition_datetime+mgrs_tile+platform+spatial_intersection",
        "match_confidence": "unambiguous",
        "scl_asset_url": "https://example.blob.core.windows.net/scl/scene.tif",
        "total_pixels": 196261,
        "valid_pixels": 196261,
        "class_counts": {str(i): 0 for i in range(12)},
        "no_data_fraction": 0.0,
        "cloud_shadow_fraction": 0.0,
        "medium_cloud_fraction": 0.0,
        "high_cloud_fraction": 0.0,
        "cirrus_fraction": 0.0,
        "snow_ice_fraction": 0.0,
        "combined_obstructed_fraction": 0.0,
        "clear_observation_fraction": 1.0,
        "bytes_read": 105970,
        "status": QualityAssessmentStatus.COMPLETED,
        "error_message": None,
        "assessed_at": datetime(2026, 8, 23, tzinfo=UTC),
    }
    defaults.update(overrides)
    return SceneQualityAssessment(**defaults)


class FakeSatelliteSceneRepository:
    def __init__(self, scene_ids: list[uuid.UUID]) -> None:
        self._known = set(scene_ids)

    def get_by_id(self, scene_id: uuid.UUID):
        if scene_id not in self._known:
            return None
        return SatelliteScene(id=scene_id)


def _override(
    sites,
    repo: FakeQualityAssessmentRepository,
    known_scene_ids: list[uuid.UUID] | None = None,
) -> None:
    app.dependency_overrides[get_monitoring_site_repository] = (
        lambda: FakeMonitoringSiteRepository(sites)
    )
    app.dependency_overrides[get_quality_assessment_repository] = lambda: repo
    app.dependency_overrides[get_satellite_scene_repository] = (
        lambda: FakeSatelliteSceneRepository(known_scene_ids or [])
    )


def _client() -> TestClient:
    return TestClient(app)


def teardown_function() -> None:
    app.dependency_overrides.clear()


def test_scene_quality_assessments_returns_persisted_assessment():
    scene_id = uuid.uuid4()
    assessment = _make_assessment(satellite_scene_id=scene_id)
    _override([], FakeQualityAssessmentRepository([assessment]), known_scene_ids=[scene_id])

    response = _client().get(f"/v1/scenes/{scene_id}/quality-assessments")

    assert response.status_code == 200
    body = response.json()
    assert body["satellite_scene_id"] == str(scene_id)
    assert len(body["assessments"]) == 1
    assert body["assessments"][0]["status"] == "completed"
    assert body["assessments"][0]["clear_observation_fraction"] == 1.0


def test_scene_quality_assessments_empty_when_none_persisted():
    scene_id = uuid.uuid4()
    _override([], FakeQualityAssessmentRepository([]), known_scene_ids=[scene_id])

    response = _client().get(f"/v1/scenes/{scene_id}/quality-assessments")

    assert response.status_code == 200
    assert response.json()["assessments"] == []


def test_site_scene_quality_summary_reports_assessed_suitable_and_unassessed_counts():
    site = _make_site()
    assessments = [
        _make_assessment(monitoring_site_id=site.id, satellite_scene_id=uuid.uuid4())
        for _ in range(3)
    ]
    latest = datetime(2026, 8, 8, 7, 46, 9, tzinfo=UTC)
    repo = FakeQualityAssessmentRepository(
        assessments,
        total_catalogued_scenes=14,
        suitable_count=3,
        latest_assessed_acquisition=latest,
    )
    _override([site], repo)

    response = _client().get(f"/v1/sites/{site.id}/scene-quality-summary")

    assert response.status_code == 200
    body = response.json()
    assert body["total_catalogued_scenes"] == 14
    assert body["assessed_scene_count"] == 3
    assert body["technically_suitable_count"] == 3
    assert body["unassessed_scene_count"] == 11
    assert body["failed_count"] == 0
    assert body["latest_assessed_acquisition"].startswith("2026-08-08")
    assert "search AOI" in body["aoi_label"]
    assert "not a facility boundary" in body["aoi_label"]


def test_scene_quality_assessments_not_found_scene():
    _override([], FakeQualityAssessmentRepository([]), known_scene_ids=[])
    response = _client().get(f"/v1/scenes/{uuid.uuid4()}/quality-assessments")
    assert response.status_code == 404


def test_site_scene_quality_summary_not_found_site():
    _override([], FakeQualityAssessmentRepository([]))
    response = _client().get(f"/v1/sites/{uuid.uuid4()}/scene-quality-summary")
    assert response.status_code == 404


def test_site_scene_quality_summary_handles_zero_assessments():
    site = _make_site()
    repo = FakeQualityAssessmentRepository([], total_catalogued_scenes=14, suitable_count=0)
    _override([site], repo)

    response = _client().get(f"/v1/sites/{site.id}/scene-quality-summary")

    assert response.status_code == 200
    body = response.json()
    assert body["assessed_scene_count"] == 0
    assert body["unassessed_scene_count"] == 14
    assert body["aoi_label"] is None
    assert body["latest_assessed_acquisition"] is None


def test_no_risk_or_environmental_wording_anywhere_in_response():
    site = _make_site()
    assessment = _make_assessment(monitoring_site_id=site.id)
    repo = FakeQualityAssessmentRepository(
        [assessment], total_catalogued_scenes=14, suitable_count=1
    )
    _override([site], repo)

    response = _client().get(f"/v1/sites/{site.id}/scene-quality-summary")
    body_text = response.text.lower()

    for forbidden in ("anomaly", "pollution", "unsafe", "risk", "unstable", "environmental change"):
        assert forbidden not in body_text
