"""Tests for persisting and publishing a reviewed spectral comparison
(Milestone 5C-2): deterministic reproduction validation, idempotent
re-publication (no duplicate runs/artifacts/files, stable checksums), and
path-traversal safety -- against the real test database but entirely
synthetic/local STAC and raster data. No live internet.
"""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import shape
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.models.monitoring_site import DataQuality, MonitoringSite, OperationalStatus, SiteType
from app.models.satellite import SatelliteScene, StacProvider
from app.models.spectral_artifact import SpectralComparisonArtifact
from app.models.spectral_comparison import SpectralComparisonRun
from app.schemas.stac import StacItem
from app.services.spectral.artifact_paths import PathTraversalError, resolve_artifact_path
from app.services.spectral.publish import (
    ExpectedComparisonValues,
    ValueMismatch,
    publish_reviewed_comparison,
    validate_against_expected,
)
from tests.helpers.synthetic_cog import build_minimal_cog

SITE_LON = 46.460532
SITE_LAT = 39.212288
RASTER_EPSG = 32638
PIXEL_SIZE = 50.0
RASTER_ORIGIN_X = 610000.0
RASTER_ORIGIN_Y = 4351000.0
RASTER_SIZE = 600

BEFORE_ITEM_ID = "TEST-PUB-S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207"
AFTER_ITEM_ID = "TEST-PUB-S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644"


class TrackingLocalRangeSource:
    def __init__(self, buf: bytes) -> None:
        self.buf = buf
        self.bytes_read = 0

    def read_range(self, offset: int, length: int) -> bytes:
        chunk = self.buf[offset : offset + length]
        self.bytes_read += len(chunk)
        return chunk


def _reflectance_band_bytes(fill_dn: int) -> bytes:
    raster = np.full((RASTER_SIZE, RASTER_SIZE), fill_dn, dtype=np.uint16)
    return build_minimal_cog(
        pixel_values=raster,
        tile_width=32,
        tile_length=32,
        epsg=RASTER_EPSG,
        origin_x=RASTER_ORIGIN_X,
        origin_y=RASTER_ORIGIN_Y,
        pixel_size=PIXEL_SIZE,
        compression=8,
        predictor=2,
        bits_per_sample=16,
    )


def _scl_bytes(fill_value: int) -> bytes:
    raster = np.full((RASTER_SIZE, RASTER_SIZE), fill_value, dtype=np.uint8)
    return build_minimal_cog(
        pixel_values=raster,
        tile_width=32,
        tile_length=32,
        epsg=RASTER_EPSG,
        origin_x=RASTER_ORIGIN_X,
        origin_y=RASTER_ORIGIN_Y,
        pixel_size=PIXEL_SIZE,
        compression=8,
        predictor=1,
        bits_per_sample=8,
    )


def _build_pc_item(*, item_id, platform, dt, hrefs, mgrs_tile="38SPJ", baseline="05.12"):
    proj_transform = [PIXEL_SIZE, 0.0, RASTER_ORIGIN_X, 0.0, -PIXEL_SIZE, RASTER_ORIGIN_Y]
    assets = {
        band: {
            "href": href,
            "type": "image/tiff; application=geotiff; profile=cloud-optimized",
            "proj:transform": proj_transform,
            "proj:epsg": RASTER_EPSG,
        }
        for band, href in hrefs.items()
    }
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
            "properties": {
                "datetime": dt.isoformat().replace("+00:00", "Z"),
                "platform": platform,
                "s2:mgrs_tile": mgrs_tile,
                "s2:processing_baseline": baseline,
            },
            "assets": assets,
            "links": [],
        }
    )


class FakeStacClient:
    provider_name = "planetary_computer"

    def __init__(self, items: list[StacItem]) -> None:
        self._items = items

    def search(self, params):
        return self._items


def _sign_fn(href: str) -> tuple[str, str]:
    return f"{href}?sig=FAKE", href


def _range_source_factory_factory(raster_bytes_by_href: dict[str, bytes]):
    def factory(signed_href: str):
        base_href = signed_href.split("?", 1)[0]
        return TrackingLocalRangeSource(raster_bytes_by_href[base_href])

    return factory


@pytest.fixture
def site(db_session):
    slug = f"spectral-publish-{uuid.uuid4().hex[:8]}"
    monitoring_site = MonitoringSite(
        name="Spectral Publish Test Site",
        slug=slug,
        site_type=SiteType.TAILINGS_FACILITY,
        operational_status=OperationalStatus.ACTIVE,
        marz="Syunik",
        location=from_shape(
            shape({"type": "Point", "coordinates": [SITE_LON, SITE_LAT]}), srid=4326
        ),
        data_quality=DataQuality.PROVISIONAL,
    )
    db_session.add(monitoring_site)
    db_session.commit()
    db_session.refresh(monitoring_site)

    yield monitoring_site

    run_ids = list(
        db_session.scalars(
            select(SpectralComparisonRun.id).where(
                SpectralComparisonRun.monitoring_site_id == monitoring_site.id
            )
        )
    )
    if run_ids:
        db_session.execute(
            delete(SpectralComparisonArtifact).where(
                SpectralComparisonArtifact.comparison_run_id.in_(run_ids)
            )
        )
        db_session.execute(
            delete(SpectralComparisonRun).where(SpectralComparisonRun.id.in_(run_ids))
        )
    scene_ids = list(
        db_session.scalars(
            select(SatelliteScene.id).where(
                SatelliteScene.external_item_id.in_([BEFORE_ITEM_ID, AFTER_ITEM_ID])
            )
        )
    )
    if scene_ids:
        db_session.execute(delete(SatelliteScene).where(SatelliteScene.id.in_(scene_ids)))
    db_session.execute(delete(MonitoringSite).where(MonitoringSite.id == monitoring_site.id))
    db_session.commit()


def _make_scene(db_session, *, external_item_id, platform, dt, relative_orbit):
    scene = SatelliteScene(
        provider=StacProvider.COPERNICUS,
        collection="sentinel-2-l2a",
        external_item_id=external_item_id,
        platform=platform,
        constellation="sentinel-2",
        acquisition_datetime=dt,
        relative_orbit=relative_orbit,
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
        cloud_cover=1.0,
        asset_metadata={},
        raw_stac_item={"id": external_item_id},
        checksum="a" * 64,
    )
    db_session.add(scene)
    db_session.flush()
    return scene


@pytest.fixture
def scene_pair(db_session, site):
    dt_before = datetime(2026, 7, 26, 7, 58, 11, tzinfo=UTC)
    dt_after = datetime(2026, 8, 8, 7, 46, 9, tzinfo=UTC)
    before = _make_scene(
        db_session,
        external_item_id=BEFORE_ITEM_ID,
        platform="sentinel-2a",
        dt=dt_before,
        relative_orbit=135,
    )
    after = _make_scene(
        db_session,
        external_item_id=AFTER_ITEM_ID,
        platform="sentinel-2b",
        dt=dt_after,
        relative_orbit=135,
    )
    db_session.commit()
    return before, after


_BEFORE_DN = {"B02": 800, "B03": 900, "B04": 1200, "B08": 3200, "B11": 1500, "B12": 1200}
_AFTER_DN = {"B02": 820, "B03": 920, "B04": 1250, "B08": 3000, "B11": 1600, "B12": 1300}


def _fake_clients(before, after):
    hrefs_before = {b: f"https://example.blob/before/{b}.tif" for b in _BEFORE_DN}
    hrefs_before["SCL"] = "https://example.blob/before/SCL.tif"
    hrefs_after = {b: f"https://example.blob/after/{b}.tif" for b in _AFTER_DN}
    hrefs_after["SCL"] = "https://example.blob/after/SCL.tif"

    raster_bytes = {}
    for b, dn in _BEFORE_DN.items():
        raster_bytes[hrefs_before[b]] = _reflectance_band_bytes(dn)
    raster_bytes[hrefs_before["SCL"]] = _scl_bytes(4)
    for b, dn in _AFTER_DN.items():
        raster_bytes[hrefs_after[b]] = _reflectance_band_bytes(dn)
    raster_bytes[hrefs_after["SCL"]] = _scl_bytes(4)

    pc_item_before = _build_pc_item(
        item_id="pc-before",
        platform="Sentinel-2A",
        dt=before.acquisition_datetime,
        hrefs=hrefs_before,
    )
    pc_item_after = _build_pc_item(
        item_id="pc-after",
        platform="Sentinel-2B",
        dt=after.acquisition_datetime,
        hrefs=hrefs_after,
    )
    pc_client = FakeStacClient([pc_item_before, pc_item_after])
    range_source_factory = _range_source_factory_factory(raster_bytes)
    return pc_client, range_source_factory


def _known_good_expected() -> ExpectedComparisonValues:
    """Discovered by running the publish pipeline once against this
    module's fixed synthetic data and reading back its own deterministic
    output -- exercises the exact same "reproduce and compare" gate the
    real Artsvanik publication used, just against synthetic data.
    """
    return ExpectedComparisonValues(
        square_grid_pixel_count=40401,
        circular_aoi_pixel_count=31416,
        intersection_valid_pixel_count=31416,
        aoi_pixel_inclusion_rule="pixel_center_within_aoi_polygon",
        resolution_m=50.0,
        target_crs="EPSG:32638",
        before_relative_orbit=135,
        after_relative_orbit=135,
        index_medians={
            "NDVI": (0.8333333333333334, 0.7777777777777778),
            "NDWI": (-1.0952380952380951, -1.0833333333333335),
            "MNDWI": (-1.4999999999999998, -1.307692307692308),
            "NDMI": (0.6296296296296297, 0.5384615384615384),
            "NBR": (0.8333333333333334, 0.7391304347826086),
        },
    )


def _publish(session, site, before, after, *, site_dir_name, expected=None):
    pc_client, range_source_factory = _fake_clients(before, after)
    return publish_reviewed_comparison(
        session,
        settings=get_settings(),
        site=site,
        before_item_id=before.external_item_id,
        after_item_id=after.external_item_id,
        buffer_km=5.0,
        resolution_m=50.0,
        expected=expected or _known_good_expected(),
        site_dir_name=site_dir_name,
        pc_client=pc_client,
        sign_fn=_sign_fn,
        range_source_factory=range_source_factory,
    )


def test_publish_persists_exactly_one_run_and_expected_artifacts(
    db_session, site, scene_pair, tmp_path
):
    before, after = scene_pair
    get_settings.cache_clear()
    import os

    os.environ["DERIVED_DATA_ROOT"] = str(tmp_path)
    get_settings.cache_clear()
    try:
        result = _publish(db_session, site, before, after, site_dir_name="testsite")
    finally:
        del os.environ["DERIVED_DATA_ROOT"]
        get_settings.cache_clear()

    assert result.persisted is True
    assert result.validation_mismatches == []
    assert len(result.artifacts) == 20

    runs = db_session.scalars(
        select(SpectralComparisonRun).where(SpectralComparisonRun.monitoring_site_id == site.id)
    ).all()
    assert len(runs) == 1
    assert runs[0].status.value == "completed"

    artifacts = db_session.scalars(
        select(SpectralComparisonArtifact).where(
            SpectralComparisonArtifact.comparison_run_id == runs[0].id
        )
    ).all()
    assert len(artifacts) == 20

    for artifact in result.artifacts:
        target = tmp_path / "testsite" / result.comparison_run_id / f"{artifact.artifact_type}.png"
        assert target.exists()
        assert target.stat().st_size == artifact.file_size_bytes


def test_publish_is_idempotent_on_rerun(db_session, site, scene_pair, tmp_path):
    import os

    before, after = scene_pair
    os.environ["DERIVED_DATA_ROOT"] = str(tmp_path)
    get_settings.cache_clear()
    try:
        first = _publish(db_session, site, before, after, site_dir_name="testsite")
        second = _publish(db_session, site, before, after, site_dir_name="testsite")
    finally:
        del os.environ["DERIVED_DATA_ROOT"]
        get_settings.cache_clear()

    assert first.persisted is True
    assert second.persisted is True
    assert first.comparison_run_id == second.comparison_run_id

    runs = db_session.scalars(
        select(SpectralComparisonRun).where(SpectralComparisonRun.monitoring_site_id == site.id)
    ).all()
    assert len(runs) == 1

    artifacts = db_session.scalars(
        select(SpectralComparisonArtifact).where(
            SpectralComparisonArtifact.comparison_run_id == runs[0].id
        )
    ).all()
    assert len(artifacts) == 20  # not duplicated

    first_by_type = {a.artifact_type: a for a in first.artifacts}
    second_by_type = {a.artifact_type: a for a in second.artifacts}
    for artifact_type in first_by_type:
        assert first_by_type[artifact_type].id == second_by_type[artifact_type].id
        assert first_by_type[artifact_type].sha256 == second_by_type[artifact_type].sha256
        assert (
            first_by_type[artifact_type].file_size_bytes
            == second_by_type[artifact_type].file_size_bytes
        )


def test_publish_stops_before_persistence_on_value_mismatch(db_session, site, scene_pair, tmp_path):
    import os

    before, after = scene_pair
    wrong_expected = ExpectedComparisonValues(
        square_grid_pixel_count=999_999,  # deliberately wrong
        circular_aoi_pixel_count=31401,
        intersection_valid_pixel_count=31401,
        aoi_pixel_inclusion_rule="pixel_center_within_aoi_polygon",
        resolution_m=50.0,
        target_crs="EPSG:32638",
        before_relative_orbit=135,
        after_relative_orbit=135,
        index_medians={"NDVI": (1.0, 1.0)},
    )
    os.environ["DERIVED_DATA_ROOT"] = str(tmp_path)
    get_settings.cache_clear()
    try:
        result = _publish(
            db_session, site, before, after, site_dir_name="testsite", expected=wrong_expected
        )
    finally:
        del os.environ["DERIVED_DATA_ROOT"]
        get_settings.cache_clear()

    assert result.persisted is False
    assert result.artifacts == []
    assert any(m.field == "square_grid_pixel_count" for m in result.validation_mismatches)

    assert (
        db_session.scalar(
            select(SpectralComparisonRun).where(SpectralComparisonRun.monitoring_site_id == site.id)
        )
        is None
    )
    assert not (tmp_path / "testsite").exists()


def test_validate_against_expected_flags_numeric_drift_beyond_tolerance():
    class FakeReport:
        valid_pixel_stats = {
            "square_grid_pixel_count": 100,
            "circular_aoi_pixel_count": 78,
            "intersection_valid_count": 78,
        }
        processing_parameters = {
            "aoi_pixel_inclusion_rule": "pixel_center_within_aoi_polygon",
            "target_crs": "EPSG:32638",
        }
        target_resolution_m = 20.0
        index_comparisons = [
            {"name": "NDVI", "before": {"median": 0.5}, "after": {"median": 0.4}},
        ]

    expected = ExpectedComparisonValues(
        square_grid_pixel_count=100,
        circular_aoi_pixel_count=78,
        intersection_valid_pixel_count=78,
        aoi_pixel_inclusion_rule="pixel_center_within_aoi_polygon",
        resolution_m=20.0,
        target_crs="EPSG:32638",
        before_relative_orbit=135,
        after_relative_orbit=135,
        index_medians={"NDVI": (0.5, 0.401)},  # drifts by 0.001, well beyond 1e-6
    )

    mismatches = validate_against_expected(FakeReport(), expected)

    assert len(mismatches) == 1
    assert isinstance(mismatches[0], ValueMismatch)
    assert mismatches[0].field == "NDVI.after.median"


def test_site_remains_provisional_after_publish(db_session, site, scene_pair, tmp_path):
    import os

    before, after = scene_pair
    os.environ["DERIVED_DATA_ROOT"] = str(tmp_path)
    get_settings.cache_clear()
    try:
        result = _publish(db_session, site, before, after, site_dir_name="testsite")
    finally:
        del os.environ["DERIVED_DATA_ROOT"]
        get_settings.cache_clear()

    assert result.persisted is True
    db_session.refresh(site)
    assert site.data_quality == DataQuality.PROVISIONAL


# --- Path-safety (app/services/spectral/artifact_paths.py) --------------


def test_resolve_artifact_path_rejects_dotdot_traversal(tmp_path):
    with pytest.raises(PathTraversalError, match=r"\.\."):
        resolve_artifact_path(str(tmp_path), "../outside.png")


def test_resolve_artifact_path_rejects_absolute_path(tmp_path):
    # A drive-qualified absolute path is unambiguously absolute on every
    # platform this runs on.
    with pytest.raises(PathTraversalError, match="relative"):
        resolve_artifact_path(str(tmp_path), "C:/Windows/System32/config.png")


def test_resolve_artifact_path_rejects_posix_style_absolute_path(tmp_path):
    # A leading "/" with no drive letter isn't `Path.is_absolute()` on
    # Windows, but must still never resolve outside the root -- covered
    # here by the separate escapes-the-root check.
    with pytest.raises(PathTraversalError):
        resolve_artifact_path(str(tmp_path), "/etc/passwd")


def test_resolve_artifact_path_rejects_nested_dotdot(tmp_path):
    with pytest.raises(PathTraversalError):
        resolve_artifact_path(str(tmp_path), "site/run/../../../outside.png")


def test_resolve_artifact_path_accepts_legitimate_relative_path(tmp_path):
    resolved = resolve_artifact_path(str(tmp_path), "artsvanik/some-run-id/before_rgb.png")
    assert resolved == (Path(tmp_path).resolve() / "artsvanik" / "some-run-id" / "before_rgb.png")
    assert resolved.is_relative_to(Path(tmp_path).resolve())
