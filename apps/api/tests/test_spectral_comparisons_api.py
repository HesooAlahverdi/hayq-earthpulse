"""API tests for the persisted spectral-comparison endpoints
(Milestone 5C-2), against fake repositories -- no real database or
network. Covers serialization, 404s, content-type/cache headers on the
artifact-content endpoint, path-traversal rejection, and that only
registered artifacts are ever served.
"""

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.deps import (
    get_app_settings,
    get_monitoring_site_repository,
    get_spectral_comparison_repository,
)
from app.core.config import Settings
from app.main import app
from app.models.monitoring_site import DataQuality, MonitoringSite, OperationalStatus, SiteType
from app.models.spectral_artifact import SpectralComparisonArtifact
from app.models.spectral_comparison import SpectralComparisonRun, SpectralComparisonStatus


class FakeMonitoringSiteRepository:
    def __init__(self, sites: list[MonitoringSite]) -> None:
        self._sites = {site.id: site for site in sites}

    def get_by_id(self, site_id: uuid.UUID) -> MonitoringSite | None:
        return self._sites.get(site_id)


class FakeSpectralComparisonRepository:
    def __init__(
        self,
        runs: list[SpectralComparisonRun] | None = None,
        artifacts: list[SpectralComparisonArtifact] | None = None,
    ) -> None:
        self._runs = {r.id: r for r in (runs or [])}
        self._artifacts_by_run: dict[uuid.UUID, list[SpectralComparisonArtifact]] = {}
        self._artifacts_by_id = {a.id: a for a in (artifacts or [])}
        for a in artifacts or []:
            self._artifacts_by_run.setdefault(a.comparison_run_id, []).append(a)

    def list_for_site(self, site_id: uuid.UUID) -> list[SpectralComparisonRun]:
        return [r for r in self._runs.values() if r.monitoring_site_id == site_id]

    def get_by_id(self, run_id: uuid.UUID) -> SpectralComparisonRun | None:
        return self._runs.get(run_id)

    def list_artifacts_for_run(self, run_id: uuid.UUID) -> list[SpectralComparisonArtifact]:
        return self._artifacts_by_run.get(run_id, [])

    def get_artifact_by_id(self, artifact_id: uuid.UUID) -> SpectralComparisonArtifact | None:
        return self._artifacts_by_id.get(artifact_id)


def _make_site(**overrides) -> MonitoringSite:
    defaults: dict = {
        "id": uuid.uuid4(),
        "name": "Spectral API Test Site",
        "slug": "spectral-api-test-site",
        "site_type": SiteType.TAILINGS_FACILITY,
        "operational_status": OperationalStatus.ACTIVE,
        "marz": "Syunik",
        "data_quality": DataQuality.PROVISIONAL,
    }
    defaults.update(overrides)
    return MonitoringSite(**defaults)


_REQUIRED_WORDING = (
    "Observed spectral differences within an exploratory 5 km search AOI.",
    "This AOI is not the facility boundary, impact zone, or risk zone.",
    "These results do not establish pollution, leakage, structural instability, "
    "environmental damage, or safety conditions.",
)


def _make_run(**overrides) -> SpectralComparisonRun:
    defaults: dict = {
        "id": uuid.uuid4(),
        "monitoring_site_id": uuid.uuid4(),
        "before_scene_id": uuid.uuid4(),
        "after_scene_id": uuid.uuid4(),
        "control_scene_id": None,
        "algorithm_name": "Sentinel-2 L2A NDVI/NDWI/MNDWI/NDMI/NBR exploratory spectral comparison",
        "algorithm_version": "5C-1.0",
        "aoi_label": "5.0km search AOI around site point (not a facility boundary)",
        "target_resolution_m": 20,
        "mask_definition": {"no_data": [0]},
        "band_definitions": {"B02": {"description": "blue"}},
        "processing_parameters": {"target_crs": "EPSG:32638"},
        "status": SpectralComparisonStatus.COMPLETED,
        "result_summary": {
            "indices": {},
            "aoi_disclaimer": _REQUIRED_WORDING[1],
            "no_environmental_conclusion_disclaimer": _REQUIRED_WORDING[2],
            "scientific_limitations": ["SCL is not ground truth."],
        },
        "bytes_read": 32877366,
        "started_at": datetime(2026, 8, 23, tzinfo=UTC),
        "completed_at": datetime(2026, 8, 23, tzinfo=UTC),
        "error_message": None,
    }
    defaults.update(overrides)
    return SpectralComparisonRun(**defaults)


def _make_artifact(**overrides) -> SpectralComparisonArtifact:
    defaults: dict = {
        "id": uuid.uuid4(),
        "comparison_run_id": uuid.uuid4(),
        "artifact_type": "before_rgb",
        "relative_path": "artsvanik/some-run-id/before_rgb.png",
        "media_type": "image/png",
        "sha256": "a" * 64,
        "width": 501,
        "height": 655,
        "file_size_bytes": 560020,
        "created_at": datetime(2026, 8, 23, tzinfo=UTC),
    }
    defaults.update(overrides)
    return SpectralComparisonArtifact(**defaults)


def _override(
    sites, repo: FakeSpectralComparisonRepository, settings: Settings | None = None
) -> None:
    app.dependency_overrides[get_monitoring_site_repository] = (
        lambda: FakeMonitoringSiteRepository(sites)
    )
    app.dependency_overrides[get_spectral_comparison_repository] = lambda: repo
    if settings is not None:
        app.dependency_overrides[get_app_settings] = lambda: settings


def _client() -> TestClient:
    return TestClient(app)


def teardown_function() -> None:
    app.dependency_overrides.clear()


def test_list_site_spectral_comparisons_returns_runs():
    site = _make_site()
    run = _make_run(monitoring_site_id=site.id)
    _override([site], FakeSpectralComparisonRepository([run]))

    response = _client().get(f"/v1/sites/{site.id}/spectral-comparisons")

    assert response.status_code == 200
    body = response.json()
    assert len(body["runs"]) == 1
    assert body["runs"][0]["id"] == str(run.id)
    assert body["runs"][0]["status"] == "completed"


def test_list_site_spectral_comparisons_not_found_site():
    _override([], FakeSpectralComparisonRepository([]))
    response = _client().get(f"/v1/sites/{uuid.uuid4()}/spectral-comparisons")
    assert response.status_code == 404


def test_get_spectral_comparison_returns_full_result_summary():
    run = _make_run()
    _override([], FakeSpectralComparisonRepository([run]))

    response = _client().get(f"/v1/spectral-comparisons/{run.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["algorithm_version"] == "5C-1.0"
    assert body["bytes_read"] == 32877366
    assert body["result_summary"]["scientific_limitations"] == ["SCL is not ground truth."]


def test_get_spectral_comparison_not_found():
    _override([], FakeSpectralComparisonRepository([]))
    response = _client().get(f"/v1/spectral-comparisons/{uuid.uuid4()}")
    assert response.status_code == 404


def test_list_spectral_comparison_artifacts_returns_metadata_without_filesystem_path():
    run = _make_run()
    artifact = _make_artifact(comparison_run_id=run.id)
    _override([], FakeSpectralComparisonRepository([run], [artifact]))

    response = _client().get(f"/v1/spectral-comparisons/{run.id}/artifacts")

    assert response.status_code == 200
    body = response.json()
    assert len(body["artifacts"]) == 1
    returned = body["artifacts"][0]
    assert returned["id"] == str(artifact.id)
    assert returned["sha256"] == "a" * 64
    assert "relative_path" not in returned  # never expose a raw filesystem path


def test_list_spectral_comparison_artifacts_not_found_run():
    _override([], FakeSpectralComparisonRepository([]))
    response = _client().get(f"/v1/spectral-comparisons/{uuid.uuid4()}/artifacts")
    assert response.status_code == 404


def _minimal_png_bytes() -> bytes:
    import struct
    import zlib

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = bytes([0, 0, 0, 0])  # filter byte + 1 black RGB pixel
    idat = zlib.compress(raw)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def test_artifact_content_serves_correct_bytes_content_type_and_cache_control(tmp_path):
    run = _make_run()
    relative_path = "artsvanik/test-run/before_rgb.png"
    artifact = _make_artifact(comparison_run_id=run.id, relative_path=relative_path)
    (tmp_path / "artsvanik" / "test-run").mkdir(parents=True)
    png_bytes = _minimal_png_bytes()
    (tmp_path / relative_path).write_bytes(png_bytes)

    settings = Settings(derived_data_root=str(tmp_path))
    _override([], FakeSpectralComparisonRepository([run], [artifact]), settings=settings)

    response = _client().get(f"/v1/spectral-artifacts/{artifact.id}/content")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert "immutable" in response.headers["cache-control"]
    assert response.content == png_bytes


def test_artifact_content_not_found_when_row_missing():
    _override([], FakeSpectralComparisonRepository([]))
    response = _client().get(f"/v1/spectral-artifacts/{uuid.uuid4()}/content")
    assert response.status_code == 404


def test_artifact_content_404_when_registered_but_file_missing_on_disk(tmp_path):
    run = _make_run()
    artifact = _make_artifact(
        comparison_run_id=run.id, relative_path="artsvanik/missing-run/before_rgb.png"
    )
    settings = Settings(derived_data_root=str(tmp_path))
    _override([], FakeSpectralComparisonRepository([run], [artifact]), settings=settings)

    response = _client().get(f"/v1/spectral-artifacts/{artifact.id}/content")

    assert response.status_code == 404


def test_artifact_content_rejects_path_traversal_stored_in_relative_path(tmp_path):
    """Even if a row's stored relative_path somehow contained a traversal
    sequence, the content endpoint must never read outside the derived-
    data root -- defense in depth, since only this project's own get-or-
    create code ever writes relative_path."""
    run = _make_run()
    secret = tmp_path.parent / "secret.txt"
    secret.write_text("should never be served")
    artifact = _make_artifact(comparison_run_id=run.id, relative_path="../secret.txt")
    settings = Settings(derived_data_root=str(tmp_path))
    _override([], FakeSpectralComparisonRepository([run], [artifact]), settings=settings)

    response = _client().get(f"/v1/spectral-artifacts/{artifact.id}/content")

    assert response.status_code == 500
    assert "should never be served" not in response.text


def test_only_registered_artifacts_are_served_arbitrary_ids_404():
    """There is no way to request a file by path -- only by a UUID that
    must match an existing spectral_comparison_artifacts row."""
    _override([], FakeSpectralComparisonRepository([]))
    for _ in range(5):
        response = _client().get(f"/v1/spectral-artifacts/{uuid.uuid4()}/content")
        assert response.status_code == 404


def test_no_prohibited_claim_wording_anywhere_in_run_response():
    """The required disclaimer text legitimately *mentions* "safety
    conditions" (to disclaim them) -- so this checks for the specific
    prohibited verdict-style labels from the spec, not bare substrings
    like "safe" that would trivially collide with that disclaimer.
    """
    run = _make_run()
    _override([], FakeSpectralComparisonRepository([run]))

    response = _client().get(f"/v1/spectral-comparisons/{run.id}")
    body_text = response.text.lower()

    for forbidden in (
        "anomaly detected",
        "pollution detected",
        "is safe",
        "is unsafe",
        "is stable",
        "is unstable",
        "high risk",
        "low risk",
    ):
        assert forbidden not in body_text


def test_required_disclaimer_wording_present_in_result_summary():
    run = _make_run()
    _override([], FakeSpectralComparisonRepository([run]))

    response = _client().get(f"/v1/spectral-comparisons/{run.id}")
    summary = response.json()["result_summary"]

    assert summary["aoi_disclaimer"] == _REQUIRED_WORDING[1]
    assert summary["no_environmental_conclusion_disclaimer"] == _REQUIRED_WORDING[2]
