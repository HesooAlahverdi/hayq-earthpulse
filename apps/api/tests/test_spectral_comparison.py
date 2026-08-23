"""Integration-style tests for the full exploratory spectral comparison
pipeline (Milestone 5C-1) -- matching + multi-band windowed read + grid
resample + reflectance scaling + masking + indices + stats + previews +
persistence -- against the real test database but entirely synthetic/local
STAC and raster data. No live internet.
"""

import uuid
from datetime import UTC, datetime

import numpy as np
import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import shape
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.models.monitoring_site import DataQuality, MonitoringSite, OperationalStatus, SiteType
from app.models.satellite import SatelliteScene, StacProvider
from app.models.spectral_comparison import SpectralComparisonRun
from app.schemas.stac import StacItem
from app.services.spectral.comparison import SpectralComparisonError, run_spectral_comparison
from tests.helpers.synthetic_cog import build_minimal_cog

SITE_LON = 46.460532
SITE_LAT = 39.212288
RASTER_EPSG = 32638
PIXEL_SIZE = 50.0
# Origin chosen so the synthetic raster comfortably covers the real
# Artsvanik-area coordinates' 5 km search AOI at 50 m resolution.
RASTER_ORIGIN_X = 610000.0
RASTER_ORIGIN_Y = 4351000.0
RASTER_SIZE = 600

REFLECTANCE_BANDS = ("B02", "B03", "B04", "B08", "B11", "B12")

BEFORE_ITEM_ID = "TEST-S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207"
AFTER_ITEM_ID = "TEST-S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644"
CONTROL_ITEM_ID = "TEST-S2B_MSIL2A_20260726T073619_N0512_R092_T38SPJ_20260726T095434"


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


def _sign_fn_factory(calls: list[str]):
    def sign_fn(href: str) -> tuple[str, str]:
        calls.append(href)
        signed = (
            f"{href}?st=2026-01-01T00%3A00%3A00Z&se=2026-01-02T00%3A00%3A00Z"
            "&sig=FAKESIGNATURE%3D"
        )
        return signed, href

    return sign_fn


def _range_source_factory_factory(raster_bytes_by_href: dict[str, bytes], sources: list):
    def factory(signed_href: str):
        base_href = signed_href.split("?", 1)[0]
        source = TrackingLocalRangeSource(raster_bytes_by_href[base_href])
        sources.append(source)
        return source

    return factory


@pytest.fixture
def site(db_session):
    slug = f"spectral-comparison-{uuid.uuid4().hex[:8]}"
    monitoring_site = MonitoringSite(
        name="Spectral Comparison Test Site",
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

    db_session.execute(
        delete(SpectralComparisonRun).where(
            SpectralComparisonRun.monitoring_site_id == monitoring_site.id
        )
    )
    scene_ids = list(
        db_session.scalars(
            select(SatelliteScene.id).where(
                SatelliteScene.external_item_id.in_(
                    [BEFORE_ITEM_ID, AFTER_ITEM_ID, CONTROL_ITEM_ID]
                )
            )
        )
    )
    if scene_ids:
        db_session.execute(delete(SatelliteScene).where(SatelliteScene.id.in_(scene_ids)))
    db_session.execute(delete(MonitoringSite).where(MonitoringSite.id == monitoring_site.id))
    db_session.commit()


def _make_scene(db_session, *, external_item_id, platform, dt, relative_orbit, cloud_cover=1.0):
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
        cloud_cover=cloud_cover,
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


def _band_setup(before_dn: dict[str, int], after_dn: dict[str, int], before_scl=4, after_scl=4):
    hrefs_before = {b: f"https://example.blob/before/{b}.tif" for b in before_dn}
    hrefs_before["SCL"] = "https://example.blob/before/SCL.tif"
    hrefs_after = {b: f"https://example.blob/after/{b}.tif" for b in after_dn}
    hrefs_after["SCL"] = "https://example.blob/after/SCL.tif"

    raster_bytes = {}
    for b, dn in before_dn.items():
        raster_bytes[hrefs_before[b]] = _reflectance_band_bytes(dn)
    raster_bytes[hrefs_before["SCL"]] = _scl_bytes(before_scl)
    for b, dn in after_dn.items():
        raster_bytes[hrefs_after[b]] = _reflectance_band_bytes(dn)
    raster_bytes[hrefs_after["SCL"]] = _scl_bytes(after_scl)

    return hrefs_before, hrefs_after, raster_bytes


_DEFAULT_BEFORE_DN = {"B02": 800, "B03": 900, "B04": 1200, "B08": 3200, "B11": 1500, "B12": 1200}
_DEFAULT_AFTER_DN = {"B02": 820, "B03": 920, "B04": 1250, "B08": 3000, "B11": 1600, "B12": 1300}


def _run(
    db_session,
    site,
    before,
    after,
    *,
    dry_run: bool,
    output_dir,
    control_item_id=None,
    before_dn=None,
    after_dn=None,
    sign_calls=None,
):
    before_dn = before_dn or _DEFAULT_BEFORE_DN
    after_dn = after_dn or _DEFAULT_AFTER_DN
    hrefs_before, hrefs_after, raster_bytes = _band_setup(before_dn, after_dn)

    pc_item_before = _build_pc_item(
        item_id="pc-before",
        platform="Sentinel-2A",
        dt=before.acquisition_datetime,
        hrefs=hrefs_before,
    )
    pc_item_after = _build_pc_item(
        item_id="pc-after", platform="Sentinel-2B", dt=after.acquisition_datetime, hrefs=hrefs_after
    )
    pc_client = FakeStacClient([pc_item_before, pc_item_after])

    sources: list = []
    calls = sign_calls if sign_calls is not None else []
    return run_spectral_comparison(
        db_session,
        settings=get_settings(),
        site=site,
        before_item_id=before.external_item_id,
        after_item_id=after.external_item_id,
        control_item_id=control_item_id,
        buffer_km=5.0,
        resolution_m=50.0,
        dry_run=dry_run,
        output_dir=output_dir,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory(calls),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )


def test_dry_run_persists_zero_rows(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair

    report = _run(db_session, site, before, after, dry_run=True, output_dir=tmp_path)

    assert report.status == "completed"
    assert report.dry_run is True
    assert report.persisted is False
    assert (
        db_session.scalar(
            select(SpectralComparisonRun).where(SpectralComparisonRun.monitoring_site_id == site.id)
        )
        is None
    )


def test_real_run_persists_and_reports_bytes_read(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair

    report = _run(db_session, site, before, after, dry_run=False, output_dir=tmp_path)

    assert report.status == "completed"
    assert report.persisted is True
    assert report.total_bytes_read > 0

    row = db_session.scalar(
        select(SpectralComparisonRun).where(SpectralComparisonRun.monitoring_site_id == site.id)
    )
    assert row is not None
    assert row.bytes_read == report.total_bytes_read
    assert row.before_scene_id == before.id
    assert row.after_scene_id == after.id
    assert row.control_scene_id is None

    # Windowed, not a full download: total bytes read must be far smaller
    # than 14 full band rasters (600x600 x 2 bytes each for reflectance
    # bands, x1 byte for SCL) would be.
    full_download_estimate = 12 * RASTER_SIZE * RASTER_SIZE * 2 + 2 * RASTER_SIZE * RASTER_SIZE
    assert report.total_bytes_read < full_download_estimate / 2


def test_idempotency_running_twice_does_not_duplicate(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair

    _run(db_session, site, before, after, dry_run=False, output_dir=tmp_path)
    _run(db_session, site, before, after, dry_run=False, output_dir=tmp_path)

    rows = db_session.scalars(
        select(SpectralComparisonRun).where(SpectralComparisonRun.monitoring_site_id == site.id)
    ).all()
    assert len(rows) == 1


def test_orbit_mismatch_is_rejected_before_any_read(db_session, site, tmp_path):
    dt_before = datetime(2026, 7, 26, 7, 36, 19, tzinfo=UTC)
    dt_after = datetime(2026, 8, 8, 7, 46, 9, tzinfo=UTC)
    wrong_orbit_scene = _make_scene(
        db_session,
        external_item_id=CONTROL_ITEM_ID,
        platform="sentinel-2b",
        dt=dt_before,
        relative_orbit=92,
    )
    after = _make_scene(
        db_session,
        external_item_id=AFTER_ITEM_ID,
        platform="sentinel-2b",
        dt=dt_after,
        relative_orbit=135,
    )
    db_session.commit()

    with pytest.raises(SpectralComparisonError, match="same relative orbit"):
        _run(db_session, site, wrong_orbit_scene, after, dry_run=True, output_dir=tmp_path)


def test_control_scene_used_as_before_is_rejected(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair
    dt_control = datetime(2026, 7, 26, 7, 36, 19, tzinfo=UTC)
    _make_scene(
        db_session,
        external_item_id=CONTROL_ITEM_ID,
        platform="sentinel-2b",
        dt=dt_control,
        relative_orbit=92,
    )
    db_session.commit()

    with pytest.raises(SpectralComparisonError, match="control scene must not be used"):
        _run(
            db_session,
            site,
            before,
            after,
            dry_run=True,
            output_dir=tmp_path,
            control_item_id=before.external_item_id,
        )


def test_missing_before_scene_raises(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair

    class FakeMissing:
        external_item_id = "TEST-NONEXISTENT-ITEM-ID"
        acquisition_datetime = datetime(2026, 7, 26, 7, 58, 11, tzinfo=UTC)

    with pytest.raises(SpectralComparisonError, match="no catalogued Copernicus scene"):
        _run(db_session, site, FakeMissing(), after, dry_run=True, output_dir=tmp_path)


def test_ambiguous_planetary_computer_match_is_a_failed_report_not_an_exception(
    db_session, site, scene_pair, tmp_path
):
    before, after = scene_pair
    hrefs_before, hrefs_after, raster_bytes = _band_setup(_DEFAULT_BEFORE_DN, _DEFAULT_AFTER_DN)

    # Two PC candidates for the same before-scene acquisition -- genuinely
    # ambiguous, must not be guessed.
    item_a = _build_pc_item(
        item_id="pc-before-a",
        platform="Sentinel-2A",
        dt=before.acquisition_datetime,
        hrefs=hrefs_before,
    )
    item_b = _build_pc_item(
        item_id="pc-before-b",
        platform="Sentinel-2A",
        dt=before.acquisition_datetime,
        hrefs=hrefs_before,
    )
    item_after = _build_pc_item(
        item_id="pc-after", platform="Sentinel-2B", dt=after.acquisition_datetime, hrefs=hrefs_after
    )
    pc_client = FakeStacClient([item_a, item_b, item_after])
    sources: list = []

    report = run_spectral_comparison(
        db_session,
        settings=get_settings(),
        site=site,
        before_item_id=before.external_item_id,
        after_item_id=after.external_item_id,
        control_item_id=None,
        buffer_km=5.0,
        resolution_m=50.0,
        dry_run=True,
        output_dir=tmp_path,
        pc_client=pc_client,
        sign_fn=_sign_fn_factory([]),
        range_source_factory=_range_source_factory_factory(raster_bytes, sources),
    )

    assert report.status == "failed"
    assert "ambiguous" in report.error_message.lower()
    assert report.preview_paths == {}
    assert (
        db_session.scalar(
            select(SpectralComparisonRun).where(SpectralComparisonRun.monitoring_site_id == site.id)
        )
        is None
    )


def test_signed_token_never_appears_in_report_or_database(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair
    sign_calls: list[str] = []

    report = _run(
        db_session, site, before, after, dry_run=False, output_dir=tmp_path, sign_calls=sign_calls
    )

    assert sign_calls  # signing actually happened
    report_json = str(report.to_dict())
    assert "sig=" not in report_json
    assert "st=2026" not in report_json

    row = db_session.scalar(
        select(SpectralComparisonRun).where(SpectralComparisonRun.monitoring_site_id == site.id)
    )
    row_json = str(row.processing_parameters)
    assert "sig=" not in row_json
    assert "st=2026" not in row_json


def test_site_data_quality_stays_provisional_after_real_run(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair

    _run(db_session, site, before, after, dry_run=False, output_dir=tmp_path)

    db_session.refresh(site)
    assert site.data_quality == DataQuality.PROVISIONAL


def test_indices_and_stats_present_for_all_five_formulas(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair

    report = _run(db_session, site, before, after, dry_run=True, output_dir=tmp_path)

    names = {ic["name"] for ic in report.index_comparisons}
    assert names == {"NDVI", "NDWI", "MNDWI", "NDMI", "NBR"}
    for ic in report.index_comparisons:
        assert ic["label"] == "observed spectral differences within the exploratory search AOI"
        assert ic["before"]["valid_pixel_count"] > 0
        assert ic["after"]["valid_pixel_count"] > 0


def test_previews_are_written_for_dry_run(db_session, site, scene_pair, tmp_path):
    before, after = scene_pair

    report = _run(db_session, site, before, after, dry_run=True, output_dir=tmp_path)

    expected_names = {
        "before_rgb",
        "after_rgb",
        "before_false_color",
        "after_false_color",
        "valid_pixel_mask",
    }
    for index_name in ("ndvi", "ndwi", "mndwi", "ndmi", "nbr"):
        expected_names.add(f"index_{index_name}_before")
        expected_names.add(f"index_{index_name}_after")
        expected_names.add(f"index_{index_name}_difference")

    assert set(report.preview_paths.keys()) == expected_names
    for path_str in report.preview_paths.values():
        path = __import__("pathlib").Path(path_str)
        assert path.exists()
        assert path.stat().st_size > 0
        assert path.parent == tmp_path


# --- Circular AOI masking (square-grid-vs-circle validation fix) --------


def _decode_rgba_png(path):
    import struct
    import zlib

    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"

    pos = 8
    idat = b""
    width = height = color_type = None
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        tag = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        if tag == b"IHDR":
            width, height, _bit_depth, color_type = struct.unpack(">IIBB", payload[:10])
        elif tag == b"IDAT":
            idat += payload
        pos += 8 + length + 4

    channels = 4 if color_type == 6 else 3
    raw = zlib.decompress(idat)
    stride = 1 + width * channels
    arr = np.zeros((height, width, channels), dtype=np.uint8)
    for row in range(height):
        row_bytes = raw[row * stride + 1 : row * stride + 1 + width * channels]
        arr[row] = np.frombuffer(row_bytes, dtype=np.uint8).reshape(width, channels)
    return arr


def test_square_grid_pixel_count_exceeds_circular_aoi_pixel_count(
    db_session, site, scene_pair, tmp_path
):
    """Regression test for the square-grid-vs-circle bug: a 501x501 grid
    reporting 251001 "valid" pixels for a 5 km circular AOI was wrong --
    the circle only covers ~78.5% of its bounding square."""
    before, after = scene_pair

    report = _run(db_session, site, before, after, dry_run=True, output_dir=tmp_path)

    stats = report.valid_pixel_stats
    assert stats["square_grid_pixel_count"] == report.grid["width"] * report.grid["height"]
    assert stats["circular_aoi_pixel_count"] < stats["square_grid_pixel_count"]
    ratio = stats["circular_aoi_pixel_count"] / stats["square_grid_pixel_count"]
    assert 0.60 < ratio < 0.90  # pi/4 ~= 0.785, generous tolerance for grid snapping
    # Every downstream count must be bounded by the circular AOI count --
    # never by the larger square grid count.
    assert stats["before_valid_count"] <= stats["circular_aoi_pixel_count"]
    assert stats["after_valid_count"] <= stats["circular_aoi_pixel_count"]
    assert stats["intersection_valid_count"] <= stats["circular_aoi_pixel_count"]


def test_processing_parameters_document_the_aoi_inclusion_rule(
    db_session, site, scene_pair, tmp_path
):
    before, after = scene_pair

    report = _run(db_session, site, before, after, dry_run=True, output_dir=tmp_path)

    rule = report.processing_parameters["aoi_pixel_inclusion_rule"]
    assert rule == "pixel_center_within_aoi_polygon"


def test_preview_corners_are_transparent_outside_the_circular_aoi(
    db_session, site, scene_pair, tmp_path
):
    """Decodes an actual generated preview PNG and confirms the square
    grid's four corners -- outside the circle -- are fully transparent
    (alpha=0), never opaque zero-valued data."""
    before, after = scene_pair

    report = _run(db_session, site, before, after, dry_run=True, output_dir=tmp_path)

    path = __import__("pathlib").Path(report.preview_paths["before_rgb"])
    image = _decode_rgba_png(path)
    assert image.shape[2] == 4  # RGBA

    grid_width = report.grid["width"]
    grid_height = report.grid["height"]
    # The image panel occupies the top grid_height rows (the caption bar
    # is appended below); corners of the *data* area map to corners of
    # the square analysis grid.
    corners = [
        (0, 0),
        (0, grid_width - 1),
        (grid_height - 1, 0),
        (grid_height - 1, grid_width - 1),
    ]
    for row, col in corners:
        assert image[row, col, 3] == 0, f"corner ({row},{col}) must be transparent (outside AOI)"

    # The AOI's actual center must be opaque (inside the circle).
    assert image[grid_height // 2, grid_width // 2, 3] == 255


def test_index_difference_statistics_exclude_pixels_outside_the_circle(
    db_session, site, scene_pair, tmp_path
):
    """Even with cloud-free, fully-valid-reflectance synthetic data
    everywhere, the reported valid pixel counts for every index must stay
    at or below the circular AOI count -- never the full square grid."""
    before, after = scene_pair

    report = _run(db_session, site, before, after, dry_run=True, output_dir=tmp_path)

    circular_count = report.valid_pixel_stats["circular_aoi_pixel_count"]
    square_count = report.valid_pixel_stats["square_grid_pixel_count"]
    assert circular_count < square_count

    for ic in report.index_comparisons:
        assert ic["before"]["valid_pixel_count"] <= circular_count
        assert ic["after"]["valid_pixel_count"] <= circular_count
