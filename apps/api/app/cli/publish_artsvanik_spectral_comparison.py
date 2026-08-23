"""One-time, explicitly authorized persistence and publication of exactly
one reviewed exploratory spectral comparison for the Artsvanik Tailings
Storage Facility (Milestone 5C-2). See app/services/spectral/publish.py
for what this does and why.

Authorized scene pair only -- this script does not accept a different
pair via arguments, by design (see docs/spectral-comparison.md):

    Before: S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207
    After:  S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644

Before persisting, this reproduces the comparison as a dry run and
compares it against the human-reviewed, approved figures below (full
precision, not the rounded display values) -- any drift beyond
`app.services.spectral.publish.DETERMINISM_TOLERANCE` stops the script
before anything is written to the database or disk.

Usage:
    python -m app.cli.publish_artsvanik_spectral_comparison
"""

from __future__ import annotations

import json
import sys

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.services.spectral.publish import ExpectedComparisonValues, publish_reviewed_comparison

SITE_SLUG = "artsvanik-tailings-storage-facility"
SITE_DIR_NAME = "artsvanik"
BEFORE_ITEM_ID = "S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207"
AFTER_ITEM_ID = "S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644"
BUFFER_KM = 5.0
RESOLUTION_M = 20.0

# The human-reviewed, approved figures from the corrected circular-AOI
# dry run (see docs/spectral-comparison.md "Circular AOI masking"). A
# fresh run must reproduce these, at full precision, before this script
# will persist anything.
EXPECTED = ExpectedComparisonValues(
    square_grid_pixel_count=251_001,
    circular_aoi_pixel_count=196_261,
    intersection_valid_pixel_count=196_261,
    aoi_pixel_inclusion_rule="pixel_center_within_aoi_polygon",
    resolution_m=RESOLUTION_M,
    target_crs="EPSG:32638",
    before_relative_orbit=135,
    after_relative_orbit=135,
    index_medians={
        "NDVI": (0.5709147252504011, 0.5006039457790901),
        "NDWI": (-0.5726655745377954, -0.5403087478559176),
        "MNDWI": (-0.5212274690898256, -0.5201943516550257),
        "NDMI": (0.10899344848123887, 0.056055502488562683),
        "NBR": (0.3665356613620257, 0.2934028772854932),
    },
)


def main() -> int:
    settings = get_settings()
    session = SessionLocal()
    try:
        site = MonitoringSiteRepository(session).get_by_slug(SITE_SLUG)
        if site is None:
            print(f"error: no monitoring site found with slug {SITE_SLUG!r}", file=sys.stderr)
            return 2

        result = publish_reviewed_comparison(
            session,
            settings=settings,
            site=site,
            before_item_id=BEFORE_ITEM_ID,
            after_item_id=AFTER_ITEM_ID,
            buffer_km=BUFFER_KM,
            resolution_m=RESOLUTION_M,
            expected=EXPECTED,
            site_dir_name=SITE_DIR_NAME,
        )
    except Exception as exc:
        session.rollback()
        print(f"error: publication failed and was rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    if not result.persisted:
        print("NOT PERSISTED -- reproduction drifted from approved values:", file=sys.stderr)
        for mismatch in result.validation_mismatches:
            print(
                f"  {mismatch.field}: expected={mismatch.expected!r} actual={mismatch.actual!r}",
                file=sys.stderr,
            )
        print(json.dumps(result.to_dict(), indent=2, default=str))
        return 3

    print(json.dumps(result.to_dict(), indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
