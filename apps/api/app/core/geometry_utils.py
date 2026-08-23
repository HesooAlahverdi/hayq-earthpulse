"""Geometry helpers for satellite scene discovery (Milestone 5A).

`build_circular_aoi` builds a **search AOI only** -- a buffer used purely
to ask a STAC provider "what scenes cover roughly this area". It is never
a facility boundary, an impact zone, or a risk zone, and nothing in this
module makes any claim about environmental effect or safety.
"""

from __future__ import annotations

from typing import Any

from pyproj import Transformer
from shapely.geometry import Point, mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import transform


def utm_epsg_for_lonlat(lon: float, lat: float) -> int:
    """Returns the EPSG code of the UTM zone containing (lon, lat), so a
    buffer can be computed in meters rather than in degrees.
    """
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def build_circular_aoi(lon: float, lat: float, buffer_km: float) -> dict[str, Any]:
    """Builds a circular buffer polygon of `buffer_km` kilometers around
    (lon, lat), returned as a GeoJSON geometry dict in WGS84 (EPSG:4326).

    The buffer is computed in a local UTM projection (meters), not directly
    in degrees, so it is a real `buffer_km`-kilometer radius regardless of
    latitude.
    """
    if buffer_km <= 0:
        raise ValueError("buffer_km must be positive")

    utm_epsg = utm_epsg_for_lonlat(lon, lat)
    to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{utm_epsg}", always_xy=True).transform
    to_wgs84 = Transformer.from_crs(f"EPSG:{utm_epsg}", "EPSG:4326", always_xy=True).transform

    point_utm = transform(to_utm, Point(lon, lat))
    buffer_utm = point_utm.buffer(buffer_km * 1000.0, quad_segs=32)
    buffer_wgs84 = transform(to_wgs84, buffer_utm)
    return mapping(buffer_wgs84)


def distance_meters(lon: float, lat: float, geometry: BaseGeometry) -> float:
    """Distance in meters from (lon, lat) to the nearest point of
    `geometry` (a WGS84 shapely geometry), computed via a local UTM
    projection so the result is in real meters rather than degrees.
    """
    utm_epsg = utm_epsg_for_lonlat(lon, lat)
    to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{utm_epsg}", always_xy=True).transform

    point_utm = transform(to_utm, Point(lon, lat))
    geometry_utm = transform(to_utm, geometry)
    return point_utm.distance(geometry_utm)
