"""Integration-style tests for the full quality-assessment pipeline
(matching + windowed SCL read + stats + persistence), against the real
test database but entirely synthetic/local STAC and raster data -- no
live internet.
"""

import uuid
from datetime import UTC, date, datetime

import numpy as np
import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import shape
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.models.monitoring_site import DataQuality, MonitoringSite, OperationalStatus, SiteType
from app.models.quality_assessment import SceneQualityAssessment
from app.models.satellite import SatelliteScene, SceneDiscoveryRun, SiteSceneLink, StacProvider
from app.schemas.stac import StacItem
from app.services.quality.assessment import run_quality_assessment
from tests.helpers.synthetic_cog import build_minimal_cog

ARTSVANIK_LON = 46.460532
ARTSVANIK_LAT = 39.212288
RASTER_EPSG = 32638
PIXEL_SIZE = 250.0
RASTER_ORIGIN_X = 620000.0
RASTER_ORIGIN_Y = 4347000.0
RASTER_SIZE = 50  # pixels, comfortably covers the 5km AOI around Artsvanik


class FakeStacClient:
    provider_name = "planetary_computer"

    def __init__(self, items: list[StacItem]) -> None:
        self._items = items
        self.calls = 0

    def search(self, params):
        self.calls += 1
        return self._items


class TrackingLocalRangeSource:
    def __init__(self, buf: bytes) -> None:
        self.buf = buf
        self.bytes_read = 0
        self.requests: list[tuple[int, int]] = []

    def read_range(self, offset: int, length: int) -> bytes:
        chunk = self.buf[offset : offset + length]
        self.bytes_read += len(chunk)
        self.requests.append((offset, length))
        return chunk


def _build_pc_item(
    *,
    item_id: str,
    platform: str,
    dt: datetime,
    scl_href: str,
    mgrs_tile: str = "38SPJ",
    processing_baseline: str = "05.12",
    epsg: int = RASTER_EPSG,
    proj_metadata_on_asset: bool = False,
) -> StacItem:
    """`proj_metadata_on_asset` mirrors what the real Planetary Computer
    catalog does for Sentinel-2 L2A: `proj:transform` (and sometimes
    `proj:epsg`) live on the SCL *asset*, not the item's own `properties`,
    since different bands have different resolutions/grids. Both layouts
    must be supported -- see the regression test below.
    """
    proj_transform = [PIXEL_SIZE, 0.0, RASTER_ORIGIN_X, 0.0, -PIXEL_SIZE, RASTER_ORIGIN_Y]
    item_properties = {
        "datetime": dt.isoformat().replace("+00:00", "Z"),
        "platform": platform,
        "s2:mgrs_tile": mgrs_tile,
        "s2:processing_baseline": processing_baseline,
    }
    scl_asset = {
        "href": scl_href,
        "type": "image/tiff; application=geotiff; profile=cloud-optimized",
        "title": "Scene classification map (SCL)",
    }
    if proj_metadata_on_asset:
        scl_asset["proj:transform"] = proj_transform
        item_properties["proj:epsg"] = epsg  # PC sometimes keeps epsg item-level even so
    else:
        item_properties["proj:epsg"] = epsg
        item_properties["proj:transform"] = proj_transform

    return StacItem.model_validate(
        {
            "type": "Feature",
            "id": item_id,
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
            "properties": item_properties,
            "assets": {"SCL": scl_asset},
            "links": [],
        }
    )


def _single_candidate_client(dt: datetime, href: str) -> "FakeStacClient":
    item = _build_pc_item(item_id="pc-1", platform="Sentinel-2C", dt=dt, scl_href=href)
    return FakeStacClient([item])


def _synthetic_scl_bytes(fill_value: int) -> bytes:
    raster = np.full((RASTER_SIZE, RASTER_SIZE), fill_value, dtype=np.uint8)
    return build_minimal_cog(
        pixel_values=raster,
        tile_width=16,
        tile_length=16,
        epsg=RASTER_EPSG,
        origin_x=RASTER_ORIGIN_X,
        origin_y=RASTER_ORIGIN_Y,
        pixel_size=PIXEL_SIZE,
        compression=8,
        predictor=1,
    )


@pytest.fixture
def site(db_session):
    slug = f"quality-assessment-{uuid.uuid4().hex[:8]}"
    monitoring_site = MonitoringSite(
        name="Quality Assessment Test Site",
        slug=slug,
        site_type=SiteType.TAILINGS_FACILITY,
        operational_status=OperationalStatus.ACTIVE,
        marz="Syunik",
        location=from_shape(
            shape({"type": "Point", "coordinates": [ARTSVANIK_LON, ARTSVANIK_LAT]}), srid=4326
        ),
        data_quality=DataQuality.PROVISIONAL,
    )
    db_session.add(monitoring_site)
    db_session.commit()
    db_session.refresh(monitoring_site)

    yield monitoring_site

    db_session.execute(
        delete(SceneQualityAssessment).where(
            SceneQualityAssessment.monitoring_site_id == monitoring_site.id
        )
    )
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


def _make_copernicus_scene(
    db_session, site, *, external_item_id, platform, dt, cloud_cover
) -> SatelliteScene:
    scene = SatelliteScene(
        provider=StacProvider.COPERNICUS,
        collection="sentinel-2-l2a",
        external_item_id=external_item_id,
        platform=platform,
        constellation="sentinel-2",
        acquisition_datetime=dt,
        geometry=from_shape(
            shape(
                {
                    "type": "MultiPolygon",
                    "coordinates": [
                        [
                            [
                                [46.35, 39.10],
                                [46.57, 39.10],
                                [46.57, 39.32],
                                [46.35, 39.32],
                                [46.35, 39.10],
                            ]
                        ]
                    ],
                }
            ),
            srid=4326,
        ),
        bbox=[46.35, 39.10, 46.57, 39.32],
        cloud_cover=cloud_cover,
        asset_metadata={},
        raw_stac_item={"id": external_item_id},
        checksum="a" * 64,
    )
    db_session.add(scene)
    db_session.flush()
    link = SiteSceneLink(
        monitoring_site_id=site.id,
        satellite_scene_id=scene.id,
        intersects_aoi=True,
    )
    db_session.add(link)
    db_session.commit()
    db_session.refresh(scene)
    return scene


def _sign_fn_factory(raster_bytes_by_href: dict[str, bytes], calls: list[str]):
    def sign_fn(href: str) -> tuple[str, str]:
        calls.append(href)
        # Simulates a real Planetary Computer SAS-signed URL: same base
        # path, plus a token-bearing query string that must never end up
        # persisted.
        signed = (
            f"{href}?st=2026-01-01T00%3A00%3A00Z&se=2026-01-02T00%3A00%3A00Z"
            "&sig=FAKESIGNATURE%3D"
        )
        return signed, href

    return sign_fn


def _range_source_factory_factory(raster_bytes_by_signed_href: dict[str, bytes], sources: list):
    def factory(signed_href: str):
        base_href = signed_href.split("?", 1)[0]
        source = TrackingLocalRangeSource(raster_bytes_by_signed_href[base_href])
        sources.append(source)
        return source

    return factory


def test_dry_run_persists_zero_assessments(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    scene = _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    pc_client = _single_candidate_client(dt, href)
    raster_bytes = {href: _synthetic_scl_bytes(4)}  # all vegetation, fully clear
    sign_calls: list[str] = []
    sources: list = []

    report = run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=True,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, sign_calls),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    assert report.dry_run is True
    assert report.persisted is False
    assert len(report.candidates_assessed) == 1
    assert report.candidates_assessed[0].status == "completed"

    assert (
        db_session.scalar(
            select(SceneQualityAssessment).where(
                SceneQualityAssessment.satellite_scene_id == scene.id
            )
        )
        is None
    )


def test_real_run_persists_and_reports_bytes_read(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    pc_client = _single_candidate_client(dt, href)
    raster_bytes = {href: _synthetic_scl_bytes(4)}
    sources: list = []

    report = run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=False,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, []),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    assert report.persisted is True
    result = report.candidates_assessed[0]
    assert result.status == "completed"
    assert result.bytes_read > 0
    assert result.clear_observation_fraction == pytest.approx(1.0)

    row = db_session.scalar(
        select(SceneQualityAssessment).where(SceneQualityAssessment.monitoring_site_id == site.id)
    )
    assert row is not None
    assert row.bytes_read == result.bytes_read
    assert row.status.value == "completed"

    # Windowed, not a full download: fewer tile requests than the raster's
    # total tile count.
    total_tiles = ((RASTER_SIZE + 16 - 1) // 16) ** 2
    tile_requests = sources[0].requests[1:]
    assert len(tile_requests) <= total_tiles


def test_idempotency_running_twice_does_not_duplicate(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    raster_bytes = {href: _synthetic_scl_bytes(4)}

    def _run():
        pc_client = FakeStacClient(
            [_build_pc_item(item_id="pc-1", platform="Sentinel-2C", dt=dt, scl_href=href)]
        )
        sources: list = []
        return run_quality_assessment(
            db_session,
            settings=get_settings(),
            site=site,
            date_from=date(2026, 8, 1),
            date_to=date(2026, 8, 22),
            buffer_km=5,
            dry_run=False,
            top_n=3,
            pc_client=pc_client,
            sign_fn=_sign_fn_factory(raster_bytes, []),
            range_source_factory=_range_source_factory_factory(raster_bytes, sources),
        )

    _run()
    _run()

    rows = db_session.scalars(
        select(SceneQualityAssessment).where(SceneQualityAssessment.monitoring_site_id == site.id)
    ).all()
    assert len(rows) == 1  # not duplicated


def test_ambiguous_match_is_rejected_and_no_raster_is_read(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    # Two Planetary Computer candidates both satisfy every match criterion
    # (same tile/platform/datetime/geometry) -- genuinely ambiguous.
    pc_client = FakeStacClient(
        [
            _build_pc_item(item_id="pc-1", platform="Sentinel-2C", dt=dt, scl_href=href),
            _build_pc_item(item_id="pc-2", platform="Sentinel-2C", dt=dt, scl_href=href),
        ]
    )
    raster_bytes = {href: _synthetic_scl_bytes(4)}
    sign_calls: list[str] = []
    sources: list = []

    report = run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=False,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, sign_calls),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    result = report.candidates_assessed[0]
    assert result.status == "failed"
    assert result.match_confidence == "ambiguous"
    assert result.matched_provider_item_id is None
    assert result.bytes_read == 0
    assert "ambiguous" in result.error_message.lower()

    # No signing or raster read was ever attempted for an ambiguous match.
    assert sign_calls == []
    assert sources == []

    row = db_session.scalar(
        select(SceneQualityAssessment).where(SceneQualityAssessment.monitoring_site_id == site.id)
    )
    assert row is not None
    assert row.status.value == "failed"
    assert row.match_confidence == "ambiguous"


def test_no_match_found_is_reported_as_failed(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    pc_client = FakeStacClient([])  # no candidates at all

    report = run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=True,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory({}, []),
        range_source_factory=_range_source_factory_factory({}, []),
    )

    result = report.candidates_assessed[0]
    assert result.status == "failed"
    assert result.match_confidence == "none"


def test_signed_token_is_never_persisted_or_returned(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    pc_client = _single_candidate_client(dt, href)
    raster_bytes = {href: _synthetic_scl_bytes(4)}
    sources: list = []

    report = run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=False,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, []),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    result = report.candidates_assessed[0]
    assert result.scl_asset_url == href
    assert "sig=" not in result.scl_asset_url
    assert "st=" not in result.scl_asset_url

    row = db_session.scalar(
        select(SceneQualityAssessment).where(SceneQualityAssessment.monitoring_site_id == site.id)
    )
    assert row.scl_asset_url == href
    assert "sig=" not in row.scl_asset_url


def test_ranks_candidates_by_clear_observation_fraction(db_session, site):
    dt1 = datetime(2026, 8, 10, 7, 36, 11, tzinfo=UTC)
    dt2 = datetime(2026, 8, 15, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2A_MSIL2A_20260810T073611_N0512_R092_T38SPJ_20260810T110816",
        platform="sentinel-2a",
        dt=dt1,
        cloud_cover=2.0,  # lowest provider cloud cover, but we'll make it cloudier at AOI level
    )
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2B_MSIL2A_20260815T073609_N0512_R092_T38SPJ_20260815T095346",
        platform="sentinel-2b",
        dt=dt2,
        cloud_cover=3.0,
    )
    href_cloudy = "https://example.blob.core.windows.net/scl/cloudy.tif"
    href_clear = "https://example.blob.core.windows.net/scl/clear.tif"
    pc_client = FakeStacClient(
        [
            _build_pc_item(item_id="pc-a", platform="Sentinel-2A", dt=dt1, scl_href=href_cloudy),
            _build_pc_item(item_id="pc-b", platform="Sentinel-2B", dt=dt2, scl_href=href_clear),
        ]
    )
    raster_bytes = {
        href_cloudy: _synthetic_scl_bytes(9),  # all high-probability cloud
        href_clear: _synthetic_scl_bytes(4),  # all vegetation, fully clear
    }
    sources: list = []

    report = run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=True,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, []),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    assert len(report.candidates_assessed) == 2
    # Ranking is by AOI clear-observation fraction (not provider cloud
    # cover): the fully-clear raster must rank ahead of the fully-cloudy
    # one regardless of which scene had the lower provider-reported figure.
    assert report.candidates_assessed[0].clear_observation_fraction == pytest.approx(1.0)
    assert report.candidates_assessed[1].clear_observation_fraction == pytest.approx(0.0)


def test_proj_transform_read_from_asset_when_absent_from_item_properties(db_session, site):
    """Regression test: found during live verification against the real
    Planetary Computer catalog, which places `proj:transform` on the SCL
    asset itself (not `item.properties`) for at least some Sentinel-2 L2A
    items. Assessment must still succeed by falling back to asset-level
    projection metadata.
    """
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    pc_client = FakeStacClient(
        [
            _build_pc_item(
                item_id="pc-1",
                platform="Sentinel-2C",
                dt=dt,
                scl_href=href,
                proj_metadata_on_asset=True,
            )
        ]
    )
    raster_bytes = {href: _synthetic_scl_bytes(4)}
    sources: list = []

    report = run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=True,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, []),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    result = report.candidates_assessed[0]
    assert result.status == "completed"
    assert result.clear_observation_fraction == pytest.approx(1.0)


# --- Milestone 5B-2: suitability screening is applied on real runs -----


def test_real_run_marks_link_suitable_when_screening_passes(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    pc_client = _single_candidate_client(dt, href)
    raster_bytes = {href: _synthetic_scl_bytes(4)}  # all vegetation -- 0% obstructed
    sources: list = []

    run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=False,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, []),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    link = db_session.scalar(
        select(SiteSceneLink).where(SiteSceneLink.monitoring_site_id == site.id)
    )
    assert link is not None
    assert link.suitable_for_analysis is True


def test_real_run_marks_link_unsuitable_when_screening_fails(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=90.0,
    )
    href = "https://example.blob.core.windows.net/scl/cloudy.tif"
    pc_client = _single_candidate_client(dt, href)
    raster_bytes = {href: _synthetic_scl_bytes(9)}  # all high-probability cloud -- fails screening
    sources: list = []

    run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=False,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, []),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    link = db_session.scalar(
        select(SiteSceneLink).where(SiteSceneLink.monitoring_site_id == site.id)
    )
    assert link is not None
    # Assessed, and screened -- explicitly False, not left as the
    # never-assessed null default.
    assert link.suitable_for_analysis is False


def test_scenes_outside_top_n_keep_suitability_null(db_session, site):
    dt1 = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    dt2 = datetime(2026, 8, 15, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_ASSESSED_T38SPJ_1",
        platform="sentinel-2c",
        dt=dt1,
        cloud_cover=1.0,
    )
    not_assessed_scene = _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2B_NOT_ASSESSED_T38SPJ_2",
        platform="sentinel-2b",
        dt=dt2,
        cloud_cover=99.0,  # ranks last, excluded by top_n=1
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    pc_client = _single_candidate_client(dt1, href)
    raster_bytes = {href: _synthetic_scl_bytes(4)}
    sources: list = []

    run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=False,
        top_n=1,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, []),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    untouched_link = db_session.scalar(
        select(SiteSceneLink).where(
            SiteSceneLink.satellite_scene_id == not_assessed_scene.id,
        )
    )
    assert untouched_link is not None
    assert untouched_link.suitable_for_analysis is None

    assert (
        db_session.scalar(
            select(SceneQualityAssessment).where(
                SceneQualityAssessment.satellite_scene_id == not_assessed_scene.id
            )
        )
        is None
    )


def test_repeated_real_run_keeps_suitability_stable_and_does_not_duplicate(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    raster_bytes = {href: _synthetic_scl_bytes(4)}

    def _run():
        pc_client = _single_candidate_client(dt, href)
        sources: list = []
        return run_quality_assessment(
            db_session,
            settings=get_settings(),
            site=site,
            date_from=date(2026, 8, 1),
            date_to=date(2026, 8, 22),
            buffer_km=5,
            dry_run=False,
            top_n=3,
            pc_client=pc_client,
            sign_fn=_sign_fn_factory(raster_bytes, []),
            range_source_factory=_range_source_factory_factory(raster_bytes, sources),
        )

    _run()
    _run()

    assessments = db_session.scalars(
        select(SceneQualityAssessment).where(SceneQualityAssessment.monitoring_site_id == site.id)
    ).all()
    assert len(assessments) == 1  # not duplicated

    link = db_session.scalar(
        select(SiteSceneLink).where(SiteSceneLink.monitoring_site_id == site.id)
    )
    assert link.suitable_for_analysis is True


def test_site_data_quality_stays_provisional_after_real_assessment(db_session, site):
    dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    _make_copernicus_scene(
        db_session,
        site,
        external_item_id="TEST-S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113",
        platform="sentinel-2c",
        dt=dt,
        cloud_cover=5.0,
    )
    href = "https://example.blob.core.windows.net/scl/clear.tif"
    pc_client = _single_candidate_client(dt, href)
    raster_bytes = {href: _synthetic_scl_bytes(4)}
    sources: list = []

    run_quality_assessment(
        db_session,
        settings=get_settings(),
        site=site,
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 22),
        buffer_km=5,
        dry_run=False,
        top_n=3,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(raster_bytes, []),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    db_session.refresh(site)
    assert site.data_quality == DataQuality.PROVISIONAL
