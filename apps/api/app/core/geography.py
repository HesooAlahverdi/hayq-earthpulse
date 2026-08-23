# Armenia's public national bounding box (approximate), used only to warn
# when an imported point falls outside the country -- not a monitoring-site
# geometry itself. Matches apps/web/lib/mapConfig.ts#ARMENIA_BOUNDS.
ARMENIA_MIN_LON = 43.45
ARMENIA_MIN_LAT = 38.74
ARMENIA_MAX_LON = 46.62
ARMENIA_MAX_LAT = 41.30


def is_valid_wgs84(lon: float, lat: float) -> bool:
    return -180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0


def is_within_armenia_bounds(lon: float, lat: float) -> bool:
    return (
        ARMENIA_MIN_LON <= lon <= ARMENIA_MAX_LON
        and ARMENIA_MIN_LAT <= lat <= ARMENIA_MAX_LAT
    )
