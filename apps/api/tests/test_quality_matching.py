from datetime import UTC, datetime, timedelta

from shapely.geometry import shape

from app.services.quality.matching import (
    MatchCandidate,
    extract_mgrs_tile,
    match_scene_to_candidates,
    normalize_platform,
)

_AOI = {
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
}
_AOI_SHAPE = shape(_AOI)
_OVERLAPPING_GEOMETRY = _AOI
_NON_OVERLAPPING_GEOMETRY = {
    "type": "Polygon",
    "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
}


def test_extract_mgrs_tile_from_copernicus_item_id():
    item_id = "S2B_MSIL2A_20260818T074609_N0512_R135_T38SPJ_20260818T095636"
    assert extract_mgrs_tile(item_id) == "38SPJ"


def test_extract_mgrs_tile_returns_none_when_absent():
    assert extract_mgrs_tile("not-a-real-item-id") is None


def test_normalize_platform_handles_case_and_separator_differences():
    assert normalize_platform("Sentinel-2C") == "sentinel-2c"
    assert normalize_platform("sentinel-2c") == "sentinel-2c"
    assert normalize_platform("Sentinel_2C") == "sentinel-2c"


def _candidate(item_id="pc-item-1", platform="Sentinel-2C", dt=None, mgrs="38SPJ", geometry=None):
    return MatchCandidate(
        item_id=item_id,
        platform=platform,
        datetime_=dt or datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC),
        mgrs_tile=mgrs,
        geometry=geometry or _OVERLAPPING_GEOMETRY,
    )


def test_unambiguous_match_when_exactly_one_candidate_satisfies_all_criteria():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2c",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=[_candidate(dt=copernicus_dt)],
    )
    assert result.confidence == "unambiguous"
    assert result.matched_item_id == "pc-item-1"
    assert result.candidate_count == 1


def test_no_match_reports_none_confidence():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2c",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=[],
    )
    assert result.confidence == "none"
    assert result.matched_item_id is None
    assert result.candidate_count == 0


def test_ambiguous_match_is_rejected_when_multiple_candidates_qualify():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    candidates = [
        _candidate(item_id="pc-item-1", dt=copernicus_dt),
        _candidate(item_id="pc-item-2", dt=copernicus_dt),
    ]
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2c",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=candidates,
    )
    assert result.confidence == "ambiguous"
    assert result.matched_item_id is None
    assert result.candidate_count == 2
    assert "ambiguous" in result.reason.lower()


def test_mgrs_tile_mismatch_is_filtered_out():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2c",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=[_candidate(mgrs="37TML", dt=copernicus_dt)],
    )
    assert result.confidence == "none"


def test_platform_mismatch_is_filtered_out():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2a",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=[_candidate(platform="Sentinel-2C", dt=copernicus_dt)],
    )
    assert result.confidence == "none"


def test_datetime_outside_tolerance_is_filtered_out():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    far_dt = copernicus_dt + timedelta(hours=6)
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2c",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=[_candidate(dt=far_dt)],
    )
    assert result.confidence == "none"


def test_datetime_within_tolerance_still_matches():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    close_dt = copernicus_dt + timedelta(seconds=30)
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2c",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=[_candidate(dt=close_dt)],
    )
    assert result.confidence == "unambiguous"


def test_non_intersecting_geometry_is_filtered_out():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2c",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=[_candidate(dt=copernicus_dt, geometry=_NON_OVERLAPPING_GEOMETRY)],
    )
    assert result.confidence == "none"


def test_match_method_is_reported_consistently():
    copernicus_dt = datetime(2026, 8, 20, 7, 36, 11, tzinfo=UTC)
    result = match_scene_to_candidates(
        copernicus_mgrs_tile="38SPJ",
        copernicus_platform="sentinel-2c",
        copernicus_datetime=copernicus_dt,
        aoi_polygon_wgs84=_AOI_SHAPE,
        candidates=[_candidate(dt=copernicus_dt)],
    )
    assert "datetime" in result.method
    assert "mgrs_tile" in result.method
    assert "platform" in result.method
    assert "spatial" in result.method
