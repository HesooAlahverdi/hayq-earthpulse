import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from app.api.deps import get_monitoring_site_repository, get_provenance_repository
from app.main import app
from app.models.monitoring_site import (
    DataQuality,
    MonitoringSite,
    OperationalStatus,
    SiteType,
)
from app.repositories.provenance import EMPTY_PROVENANCE_SUMMARY, ProvenanceSummary


class FakeMonitoringSiteRepository:
    def __init__(self, sites: list[MonitoringSite]) -> None:
        self._sites = {site.id: site for site in sites}

    def list_all(self) -> list[MonitoringSite]:
        return list(self._sites.values())

    def get_by_id(self, site_id: uuid.UUID) -> MonitoringSite | None:
        return self._sites.get(site_id)


class FakeProvenanceRepository:
    def __init__(self, summaries: dict[uuid.UUID, ProvenanceSummary] | None = None) -> None:
        self._summaries = summaries or {}

    def get_provenance_summary(self, site_id: uuid.UUID) -> ProvenanceSummary:
        return self._summaries.get(site_id, EMPTY_PROVENANCE_SUMMARY)

    def get_provenance_summaries(
        self, site_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, ProvenanceSummary]:
        return {
            site_id: self._summaries.get(site_id, EMPTY_PROVENANCE_SUMMARY) for site_id in site_ids
        }

    def list_site_sources(self, site_id: uuid.UUID) -> list:
        return []


def _make_site(**overrides: object) -> MonitoringSite:
    now = datetime.now(UTC)
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "name": "Synthetic Test Site",
        "slug": "synthetic-test-site",
        "site_type": SiteType.TAILINGS_FACILITY,
        "operational_status": OperationalStatus.ACTIVE,
        "marz": "Synthetic Marz",
        "municipality": None,
        # (0, 0) is a placeholder coordinate for tests only — never a real
        # Armenian location.
        "location": from_shape(Point(0.0, 0.0), srid=4326),
        "boundary": None,
        "source_name": None,
        "source_url": None,
        "data_quality": DataQuality.SYNTHETIC,
        "is_demo": True,
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    return MonitoringSite(**defaults)


def _override_repositories(
    sites: list[MonitoringSite],
    summaries: dict[uuid.UUID, ProvenanceSummary] | None = None,
) -> None:
    app.dependency_overrides[get_monitoring_site_repository] = lambda: FakeMonitoringSiteRepository(
        sites
    )
    app.dependency_overrides[get_provenance_repository] = lambda: FakeProvenanceRepository(
        summaries
    )


def test_list_sites_empty(client: TestClient) -> None:
    _override_repositories([])

    response = client.get("/v1/sites")

    assert response.status_code == 200
    assert response.json() == {"type": "FeatureCollection", "features": []}


def test_list_sites_returns_geojson_feature(client: TestClient) -> None:
    site = _make_site()
    _override_repositories([site])

    response = client.get("/v1/sites")

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) == 1

    feature = body["features"][0]
    assert feature["type"] == "Feature"
    assert feature["id"] == str(site.id)
    assert feature["geometry"] == {"type": "Point", "coordinates": [0.0, 0.0]}
    assert feature["properties"]["slug"] == "synthetic-test-site"
    assert feature["properties"]["site_type"] == "tailings_facility"
    assert feature["properties"]["operational_status"] == "active"
    assert feature["properties"]["data_quality"] == "synthetic"
    assert feature["properties"]["supporting_source_count"] == 0
    assert feature["properties"]["last_verified_at"] is None
    assert feature["properties"]["is_demo"] is True
    assert feature["properties"]["boundary"] is None


def test_get_site_by_id(client: TestClient) -> None:
    site = _make_site()
    _override_repositories([site])

    response = client.get(f"/v1/sites/{site.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "Feature"
    assert body["id"] == str(site.id)
    assert body["properties"]["name"] == "Synthetic Test Site"


def test_get_site_not_found(client: TestClient) -> None:
    _override_repositories([])

    response = client.get(f"/v1/sites/{uuid.uuid4()}")

    assert response.status_code == 404


def test_verified_site_without_sufficient_verification_is_downgraded(client: TestClient) -> None:
    site = _make_site(data_quality=DataQuality.VERIFIED)
    # One supporting source, but never human-verified -- should not be
    # displayed as "verified".
    summaries = {site.id: ProvenanceSummary(1, None, False)}
    _override_repositories([site], summaries)

    response = client.get(f"/v1/sites/{site.id}")

    assert response.status_code == 200
    assert response.json()["properties"]["data_quality"] == "provisional"
    assert response.json()["properties"]["supporting_source_count"] == 1


def test_verified_site_with_sufficient_verification_stays_verified(client: TestClient) -> None:
    verified_at = datetime.now(UTC)
    site = _make_site(data_quality=DataQuality.VERIFIED)
    summaries = {site.id: ProvenanceSummary(2, verified_at, True)}
    _override_repositories([site], summaries)

    response = client.get(f"/v1/sites/{site.id}")

    assert response.status_code == 200
    body = response.json()["properties"]
    assert body["data_quality"] == "verified"
    assert body["supporting_source_count"] == 2
    assert body["last_verified_at"] is not None
