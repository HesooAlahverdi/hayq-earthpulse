"""Matches a stored Copernicus Sentinel-2 scene to a Microsoft Planetary
Computer STAC item covering the same acquisition.

Item IDs are **not** assumed identical between providers (they never are
in practice -- Copernicus and Planetary Computer mint their own item IDs
for the same underlying Sentinel-2 product). Instead, a match requires
agreement across acquisition datetime, MGRS tile, platform, and spatial
intersection with the search AOI. Any scene with zero or more than one
satisfying candidate is reported as unmatched/ambiguous rather than
guessed -- see `match_scene_to_candidates`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

_MGRS_TILE_RE = re.compile(r"_T(\d{2}[A-Z]{3})_")

# Both providers catalog the same underlying Sentinel-2 acquisition, so
# their reported datetimes should agree closely; this tolerance absorbs
# provider-side metadata/precision differences, not genuine ambiguity
# between different acquisitions (which are hours/days apart).
DATETIME_TOLERANCE = timedelta(minutes=5)


def extract_mgrs_tile(copernicus_item_id: str) -> str | None:
    """Extracts e.g. "38SPJ" from a Copernicus item id containing
    "..._T38SPJ_...". Returns None if no MGRS tile segment is found.
    """
    match = _MGRS_TILE_RE.search(copernicus_item_id)
    return match.group(1) if match else None


def normalize_platform(value: str) -> str:
    return value.strip().lower().replace("_", "-").replace(" ", "-")


@dataclass(frozen=True)
class MatchCandidate:
    item_id: str
    platform: str
    datetime_: datetime
    mgrs_tile: str | None
    geometry: dict[str, Any]


@dataclass(frozen=True)
class MatchResult:
    matched_item_id: str | None
    method: str
    confidence: str  # "unambiguous" | "ambiguous" | "none"
    candidate_count: int
    reason: str | None = None


_MATCH_METHOD = "acquisition_datetime+mgrs_tile+platform+spatial_intersection"


def match_scene_to_candidates(
    *,
    copernicus_mgrs_tile: str | None,
    copernicus_platform: str,
    copernicus_datetime: datetime,
    aoi_polygon_wgs84: BaseGeometry,
    candidates: list[MatchCandidate],
) -> MatchResult:
    satisfying: list[MatchCandidate] = []

    for candidate in candidates:
        if copernicus_mgrs_tile and candidate.mgrs_tile:
            if candidate.mgrs_tile.strip().upper() != copernicus_mgrs_tile.strip().upper():
                continue
        if normalize_platform(candidate.platform) != normalize_platform(copernicus_platform):
            continue
        if abs(candidate.datetime_ - copernicus_datetime) > DATETIME_TOLERANCE:
            continue
        try:
            candidate_geom = shape(candidate.geometry)
        except (ValueError, AttributeError):
            continue
        if not candidate_geom.intersects(aoi_polygon_wgs84):
            continue
        satisfying.append(candidate)

    if not satisfying:
        return MatchResult(
            matched_item_id=None,
            method=_MATCH_METHOD,
            confidence="none",
            candidate_count=0,
            reason="no Planetary Computer candidate satisfied all match criteria",
        )

    if len(satisfying) > 1:
        return MatchResult(
            matched_item_id=None,
            method=_MATCH_METHOD,
            confidence="ambiguous",
            candidate_count=len(satisfying),
            reason=(
                f"{len(satisfying)} Planetary Computer candidates satisfied all match "
                "criteria; rejecting ambiguous match rather than guessing"
            ),
        )

    return MatchResult(
        matched_item_id=satisfying[0].item_id,
        method=_MATCH_METHOD,
        confidence="unambiguous",
        candidate_count=1,
        reason=None,
    )
