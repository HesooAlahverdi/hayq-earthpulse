"""CLI for exploratory spectral comparison (Milestone 5C-1).

Compares a fixed, caller-specified same-relative-orbit before/after pair of
already-catalogued Sentinel-2 L2A scenes over a site's search AOI: reads
only windowed COG data for B02/B03/B04/B08/B11/B12/SCL, resamples onto one
20 m analysis grid, applies reflectance scaling from product metadata,
masks cloud/shadow/cirrus/snow-ice via SCL, and computes NDVI/NDWI/MNDWI/
NDMI/NBR descriptive statistics. No environmental, pollution, stability,
leakage, or safety conclusion is ever computed or implied.

Usage:
    python -m app.cli.compare_scenes \\
        --site-slug artsvanik-tailings-storage-facility \\
        --before-item-id S2A_MSIL2A_20260726T075811_N0512_R135_T38SPJ_20260726T123207 \\
        --after-item-id S2B_MSIL2A_20260808T074609_N0512_R135_T38SPJ_20260808T094644 \\
        --buffer-km 5 \\
        --resolution-m 20 \\
        --dry-run

Drop --dry-run to persist a `spectral_comparison_runs` row. See
docs/spectral-comparison.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.services.spectral.comparison import SpectralComparisonError, run_spectral_comparison


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.compare_scenes",
        description=(
            "Exploratory spectral comparison (NDVI/NDWI/MNDWI/NDMI/NBR) between a fixed "
            "before/after Sentinel-2 L2A scene pair over a site's search AOI."
        ),
    )
    parser.add_argument("--site-slug", required=True, help="slug of an existing monitoring site")
    parser.add_argument(
        "--before-item-id", required=True, help="Copernicus external_item_id of the 'before' scene"
    )
    parser.add_argument(
        "--after-item-id", required=True, help="Copernicus external_item_id of the 'after' scene"
    )
    parser.add_argument(
        "--control-item-id",
        default=None,
        help=(
            "optional same-day cross-platform control scene's Copernicus external_item_id -- "
            "recorded for reference only, never used as the primary before/after comparison"
        ),
    )
    parser.add_argument(
        "--buffer-km",
        type=float,
        default=5.0,
        help="radius (km) of the search AOI around the site's point -- not a facility boundary",
    )
    parser.add_argument(
        "--resolution-m", type=float, default=20.0, help="target analysis grid resolution in meters"
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="directory for temporary preview PNGs (default: a fresh system temp directory)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="compare and report only -- persist nothing"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()

    output_dir = (
        Path(args.output_dir)
        if args.output_dir
        else Path(tempfile.mkdtemp(prefix="hayq_spectral_"))
    )

    session = SessionLocal()
    try:
        site = MonitoringSiteRepository(session).get_by_slug(args.site_slug)
        if site is None:
            print(f"error: no monitoring site found with slug {args.site_slug!r}", file=sys.stderr)
            return 2

        report = run_spectral_comparison(
            session,
            settings=settings,
            site=site,
            before_item_id=args.before_item_id,
            after_item_id=args.after_item_id,
            control_item_id=args.control_item_id,
            buffer_km=args.buffer_km,
            resolution_m=args.resolution_m,
            dry_run=args.dry_run,
            output_dir=output_dir,
        )
    except SpectralComparisonError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: spectral comparison failed and was rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    print(json.dumps(report.to_dict(), indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
