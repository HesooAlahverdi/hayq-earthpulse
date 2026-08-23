"""Scene discovery orchestration tests: dry-run persists nothing, real
ingestion is transactional/idempotent/duplicate-safe, provider fallback,
and the search AOI is clearly labeled as search-only. STAC responses come
from recorded fixtures via a fake in-process StacClient -- no live
internet or real provider is used.
"""

import json
import uuid
from datetime import date
from pathlib import Path

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.models.monitoring_site import DataQuality, MonitoringSite, OperationalStatus, SiteType
from app.models.satellite import SatelliteScene, SceneDiscoveryRun, SiteSceneLink
from app.schemas.stac import StacItem
from app.services.scene_discovery import run_discovery
from app.services.stac.base import StacClient, StacProviderError

FIXTURES = Path(__file__).parent / "fixtures" / "stac"


def _load_items(name: str) -> list[StacItem]:
    payload = json.loads((FIXTURES / name).read_text())
    return [StacItem.model_validate(feature) for feature in payload["features"]]


class FakeStacClient(StacClient):
    def __init__(
        self,
        provider_name: str,
        items: list[StacItem] | None = None,
        error: Exception | None = None,
    ):
        self.provider_name = provider_name
        self._items = items or []
        self._error = error
        self.calls = 0

    def search(self, params):
        self.calls += 1
        if self._error is not None:
            raise self._error
        return self._items


@pytest.fixture
def site(db_session):
    slug = f"scene-discovery-{uuid.uuid4().hex[:8]}"
    monitoring_site = MonitoringSite(
        name="Scene Discovery Test Site",
        slug=slug,
        site_type=SiteType.TAILINGS_FACILITY,
        operational_status=OperationalStatus.ACTIVE,
        marz="Syunik",
        # Same point used for the real Artsvanik candidate -- exercises the
        # 5 km AOI math at a realistic location.
        location=from_shape(Point(46.460532, 39.212288), srid=4326),
        data_quality=DataQuality.PROVISIONAL,
    )
    db_session.add(monitoring_site)
    db_session.commit()
    db_session.refresh(monitoring_site)

    yield monitoring_site

    scene_ids = list(
        db_session.scalars(
            select(SiteSceneLink.satellite_scene_id).where(
                SiteSceneLink.monitoring_site_id == monitoring_site.id
            )
        )
    )
    db_session.execute(
        delete(SiteSceneLink).where(SiteSceneLink.monitoring_site_id == monitoring_site.id)
    )
    db_session.execute(
        delete(SceneDiscoveryRun).where(SceneDiscoveryRun.monitoring_site_id == monitoring_site.id)
    )
    if scene_ids:
        db_session.execute(delete(SatelliteScene).where(SatelliteScene.id.in_(scene_ids)))
    db_session.execute(delete(MonitoringSite).where(MonitoringSite.id == monitoring_site.id))
    db_session.commit()


def _discovery_kwargs(site, primary, fallback, **overrides):
    kwargs = dict(
        settings=get_settings(),
        site=site,
        collection="sentinel-2-l2a",
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 20),
        buffer_km=5,
        cloud_cover_max=30,
        dry_run=True,
        primary_client=primary,
        fallback_client=fallback,
    )
    kwargs.update(overrides)
    return kwargs


def test_dry_run_creates_zero_rows(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", items=items)
    fallback = FakeStacClient("planetary_computer")

    report = run_discovery(db_session, **_discovery_kwargs(site, primary, fallback))

    assert report.mode == "dry_run"
    assert report.status == "validated"
    assert report.persisted is False
    assert report.items_found == 2
    assert report.items_stored == 0
    assert len(report.scenes) == 2
    assert all(not summary.stored for summary in report.scenes)

    assert (
        db_session.scalar(
            select(SceneDiscoveryRun).where(SceneDiscoveryRun.monitoring_site_id == site.id)
        )
        is None
    )
    assert (
        db_session.scalar(
            select(SatelliteScene).where(SatelliteScene.external_item_id == items[0].id)
        )
        is None
    )


def test_dry_run_reports_scene_details(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", items=items)
    fallback = FakeStacClient("planetary_computer")

    report = run_discovery(db_session, **_discovery_kwargs(site, primary, fallback))

    first = report.scenes[0]
    assert first.provider == "copernicus"
    assert first.external_item_id == items[0].id
    assert first.cloud_cover == 12.4
    assert "B04" in first.asset_names


def test_5km_aoi_is_labeled_search_only(db_session, site):
    primary = FakeStacClient("copernicus", items=[])
    fallback = FakeStacClient("planetary_computer")

    report = run_discovery(db_session, **_discovery_kwargs(site, primary, fallback, buffer_km=5))

    note = report.aoi_note.lower()
    assert "search aoi only" in note
    assert "not the facility boundary" in note
    assert "not an impact" in note
    assert "not a risk zone" in note
    assert report.buffer_km == 5


def test_real_run_persists_scenes_and_links(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", items=items)
    fallback = FakeStacClient("planetary_computer")

    report = run_discovery(db_session, **_discovery_kwargs(site, primary, fallback, dry_run=False))

    assert report.status == "completed"
    assert report.persisted is True
    assert report.items_stored == 2
    assert report.discovery_run_id is not None

    run = db_session.get(SceneDiscoveryRun, uuid.UUID(report.discovery_run_id))
    assert run is not None
    assert run.status.value == "completed"
    assert run.items_stored == 2

    scenes = db_session.scalars(
        select(SatelliteScene).where(
            SatelliteScene.external_item_id.in_([item.id for item in items])
        )
    ).all()
    assert len(scenes) == 2
    assert all(scene.provider.value == "copernicus" for scene in scenes)
    assert all(scene.checksum for scene in scenes)
    assert all(scene.raw_stac_item for scene in scenes)

    links = db_session.scalars(
        select(SiteSceneLink).where(SiteSceneLink.monitoring_site_id == site.id)
    ).all()
    assert len(links) == 2
    assert all(link.suitable_for_analysis is None for link in links)


def test_duplicate_ingestion_is_idempotent(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", items=items)
    fallback = FakeStacClient("planetary_computer")
    kwargs = _discovery_kwargs(site, primary, fallback, dry_run=False)

    first = run_discovery(db_session, **kwargs)
    second = run_discovery(db_session, **kwargs)

    assert first.items_stored == 2
    assert second.items_stored == 0

    scenes = db_session.scalars(
        select(SatelliteScene).where(
            SatelliteScene.external_item_id.in_([item.id for item in items])
        )
    ).all()
    assert len(scenes) == 2  # not duplicated despite two ingestion runs

    links = db_session.scalars(
        select(SiteSceneLink).where(SiteSceneLink.monitoring_site_id == site.id)
    ).all()
    assert len(links) == 2  # not duplicated


def test_provider_fallback_used_when_primary_fails(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", error=StacProviderError("simulated primary outage"))
    fallback = FakeStacClient("planetary_computer", items=items)

    report = run_discovery(db_session, **_discovery_kwargs(site, primary, fallback))

    assert report.fallback_used is True
    assert report.provider_used == "planetary_computer"
    assert report.items_found == 2
    assert primary.calls == 1
    assert fallback.calls == 1


def test_both_providers_failing_records_failed_run(db_session, site):
    primary = FakeStacClient("copernicus", error=StacProviderError("primary down"))
    fallback = FakeStacClient("planetary_computer", error=StacProviderError("fallback down"))

    report = run_discovery(
        db_session, **_discovery_kwargs(site, primary, fallback, dry_run=False)
    )

    assert report.status == "failed"
    assert report.error_message is not None
    assert report.discovery_run_id is not None

    run = db_session.get(SceneDiscoveryRun, uuid.UUID(report.discovery_run_id))
    assert run is not None
    assert run.status.value == "failed"
    assert run.error_message == report.error_message


def test_both_providers_failing_dry_run_persists_nothing(db_session, site):
    primary = FakeStacClient("copernicus", error=StacProviderError("primary down"))
    fallback = FakeStacClient("planetary_computer", error=StacProviderError("fallback down"))

    report = run_discovery(db_session, **_discovery_kwargs(site, primary, fallback, dry_run=True))

    assert report.status == "failed"
    assert report.discovery_run_id is None
    assert (
        db_session.scalar(
            select(SceneDiscoveryRun).where(SceneDiscoveryRun.monitoring_site_id == site.id)
        )
        is None
    )


# --- Milestone 5A-2: the exact authorized Artsvanik query --------------
#
# Same collection/date-range/buffer/cloud-cover-max as the real, approved
# `discover_scenes` invocation, but run against synthetic fixtures and a
# throwaway site -- these never touch the real Artsvanik row or the
# production scenes ingested by the actual CLI run.

_EXACT_QUERY = dict(
    collection="sentinel-2-l2a",
    date_from=date(2026, 7, 23),
    date_to=date(2026, 8, 22),
    buffer_km=5,
    cloud_cover_max=30,
)


def test_exact_authorized_query_is_idempotent(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", items=items)
    fallback = FakeStacClient("planetary_computer")
    kwargs = dict(
        settings=get_settings(),
        site=site,
        dry_run=False,
        primary_client=primary,
        fallback_client=fallback,
        **_EXACT_QUERY,
    )

    first = run_discovery(db_session, **kwargs)
    second = run_discovery(db_session, **kwargs)

    assert first.items_stored == len(items)
    assert second.items_stored == 0

    scenes = db_session.scalars(
        select(SatelliteScene).where(
            SatelliteScene.external_item_id.in_([item.id for item in items])
        )
    ).all()
    assert len(scenes) == len(items)

    links = db_session.scalars(
        select(SiteSceneLink).where(SiteSceneLink.monitoring_site_id == site.id)
    ).all()
    assert len(links) == len(items)

    runs = db_session.scalars(
        select(SceneDiscoveryRun).where(SceneDiscoveryRun.monitoring_site_id == site.id)
    ).all()
    # One audit row per invocation, even when the second stores nothing new.
    assert len(runs) == 2
    assert all(run.status.value == "completed" for run in runs)


def test_raw_stac_item_and_full_item_id_are_preserved(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", items=items)
    fallback = FakeStacClient("planetary_computer")

    run_discovery(
        db_session,
        settings=get_settings(),
        site=site,
        dry_run=False,
        primary_client=primary,
        fallback_client=fallback,
        **_EXACT_QUERY,
    )

    original = items[0]
    scene = db_session.scalar(
        select(SatelliteScene).where(SatelliteScene.external_item_id == original.id)
    )
    assert scene is not None
    # Full, untruncated item id -- not a hash, prefix, or shortened form.
    assert scene.external_item_id == original.id
    assert len(scene.external_item_id) == len(original.id)

    # The complete raw STAC item is preserved, not just the fields this
    # project happens to read out of it.
    assert scene.raw_stac_item["id"] == original.id
    assert scene.raw_stac_item["geometry"] == original.geometry
    assert scene.raw_stac_item["properties"]["eo:cloud_cover"] == original.properties.eo_cloud_cover
    assert set(scene.raw_stac_item["assets"].keys()) == set(original.assets.keys())


def test_cloud_cover_is_stored_as_provider_reported_without_aoi_framing(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", items=items)
    fallback = FakeStacClient("planetary_computer")

    run_discovery(
        db_session,
        settings=get_settings(),
        site=site,
        dry_run=False,
        primary_client=primary,
        fallback_client=fallback,
        **_EXACT_QUERY,
    )

    scene = db_session.scalar(
        select(SatelliteScene).where(SatelliteScene.external_item_id == items[0].id)
    )
    assert scene is not None
    # The stored value is exactly the provider's own scene/tile-level
    # eo:cloud_cover figure -- never recomputed or reframed as an AOI-level
    # measurement (see docs/satellite-catalog.md).
    assert scene.cloud_cover == items[0].properties.eo_cloud_cover


def test_suitable_for_analysis_stays_null_across_repeated_ingestion(db_session, site):
    items = _load_items("sentinel2_search_success.json")
    primary = FakeStacClient("copernicus", items=items)
    fallback = FakeStacClient("planetary_computer")
    kwargs = dict(
        settings=get_settings(),
        site=site,
        dry_run=False,
        primary_client=primary,
        fallback_client=fallback,
        **_EXACT_QUERY,
    )

    run_discovery(db_session, **kwargs)
    run_discovery(db_session, **kwargs)

    links = db_session.scalars(
        select(SiteSceneLink).where(SiteSceneLink.monitoring_site_id == site.id)
    ).all()
    assert len(links) == len(items)
    assert all(link.suitable_for_analysis is None for link in links)


def test_real_ingestion_never_downloads_any_asset(db_session, site):
    """Exercises the real httpx-backed Copernicus client (against a mock
    transport, not FakeStacClient) so we can assert only the single STAC
    /search request is ever made -- never a follow-up GET against any of
    the scene's own asset hrefs (bands, thumbnail, SAFE archive, metadata
    XML).
    """
    import httpx

    from app.services.stac.copernicus import CopernicusStacClient
    from app.services.stac.planetary_computer import PlanetaryComputerStacClient

    payload = json.loads((FIXTURES / "sentinel2_search_success.json").read_text())
    asset_hrefs = {
        asset["href"]
        for feature in payload["features"]
        for asset in feature["assets"].values()
    }

    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(handler)
    primary = CopernicusStacClient(
        base_url="https://stac.dataspace.copernicus.eu/v1/",
        timeout_seconds=5,
        max_retries=1,
        http_client=httpx.Client(transport=transport),
    )
    # Fallback is never exercised (primary succeeds), but must not download
    # assets either if it were.
    fallback = PlanetaryComputerStacClient(
        base_url="https://planetarycomputer.microsoft.com/api/stac/v1",
        timeout_seconds=5,
        max_retries=1,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    report = run_discovery(
        db_session,
        settings=get_settings(),
        site=site,
        dry_run=False,
        primary_client=primary,
        fallback_client=fallback,
        **_EXACT_QUERY,
    )

    assert report.status == "completed"
    assert report.items_stored == len(payload["features"])

    # Exactly one HTTP request total: the /search call. No request was
    # ever made to any asset href.
    assert len(requested_urls) == 1
    assert requested_urls[0].rstrip("/").endswith("/search")
    assert not any(url in asset_hrefs for url in requested_urls)

    scenes = db_session.scalars(
        select(SatelliteScene).where(
            SatelliteScene.external_item_id.in_(
                [feature["id"] for feature in payload["features"]]
            )
        )
    ).all()
    # Asset metadata contains only URL-shaped fields (href/type/title/roles)
    # -- never downloaded bytes or a local file path.
    for scene in scenes:
        for asset in scene.asset_metadata.values():
            assert set(asset.keys()) <= {"href", "type", "title", "roles"}
            assert asset["href"].startswith("https://")


def test_asset_metadata_strips_provider_extension_fields(db_session, site):
    """Regression test: the real Copernicus catalog returns assets carrying
    extra STAC-extension fields (file:local_path, file:size, proj:shape,
    alternate S3 URIs, ...) alongside href/type/title/roles. Discovered
    against the live provider during Milestone 5A-2 verification --
    asset_metadata must strip these down to the URL-shaped fields this
    project actually reads; the complete original object still lives in
    raw_stac_item for reproducibility.
    """
    item_payload = {
        "type": "Feature",
        "id": "S2X_MSIL2A_REGRESSION_TEST_ITEM",
        "collection": "sentinel-2-l2a",
        "bbox": [46.35, 39.10, 46.57, 39.32],
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [46.35, 39.10],
                    [46.57, 39.10],
                    [46.57, 39.32],
                    [46.35, 39.32],
                    [46.35, 39.10],
                ]
            ],
        },
        "properties": {
            "datetime": "2026-08-10T07:36:21Z",
            "platform": "sentinel-2a",
            "eo:cloud_cover": 5.0,
        },
        "assets": {
            "thumbnail": {
                "href": "https://datahub.creodias.eu/odata/v1/Assets(x)/$value",
                "type": "image/jpeg",
                "title": "Quicklook",
                "roles": ["thumbnail", "overview"],
                "file:size": 11025,
                "file:local_path": "S2X_.../S2X_...-ql.jpg",
                "file:checksum": "deadbeef",
                "proj:shape": [343, 343],
                "alternate": {"s3": {"href": "s3://eodata/Sentinel-2/..."}},
            }
        },
        "links": [],
    }
    item = StacItem.model_validate(item_payload)
    primary = FakeStacClient("copernicus", items=[item])
    fallback = FakeStacClient("planetary_computer")

    run_discovery(
        db_session,
        settings=get_settings(),
        site=site,
        dry_run=False,
        primary_client=primary,
        fallback_client=fallback,
        **_EXACT_QUERY,
    )

    scene = db_session.scalar(
        select(SatelliteScene).where(SatelliteScene.external_item_id == item.id)
    )
    assert scene is not None
    stored_asset = scene.asset_metadata["thumbnail"]
    assert set(stored_asset.keys()) == {"href", "type", "title", "roles"}
    assert "file:local_path" not in stored_asset
    assert "proj:shape" not in stored_asset
    assert "alternate" not in stored_asset

    # The complete original asset object is still preserved for
    # reproducibility, just not in the summarized asset_metadata column.
    assert scene.raw_stac_item["assets"]["thumbnail"]["file:local_path"] == (
        "S2X_.../S2X_...-ql.jpg"
    )
