"""CLI for Sentinel-2 SCL scene quality assessment (Milestone 5B-1).

Assesses the usability of already-catalogued Copernicus Sentinel-2 scenes
over a site's search AOI, using the matching Microsoft Planetary Computer
item's SCL asset (read via minimal HTTP range requests -- never a full
Sentinel product download). Quality assessment only: no environmental
change, NDVI, pollution, tailings-movement, or risk conclusion.

Usage:
    python -m app.cli.assess_scene_quality \\
        --site-slug artsvanik-tailings-storage-facility \\
        --date-from 2026-07-23 \\
        --date-to 2026-08-22 \\
        --buffer-km 5 \\
        --dry-run

Drop --dry-run to persist assessments. See
docs/scene-quality-assessment.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.services.quality.assessment import run_quality_assessment


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.assess_scene_quality",
        description="Assess catalogued Sentinel-2 scenes' SCL usability over a site's search AOI.",
    )
    parser.add_argument("--site-slug", required=True, help="slug of an existing monitoring site")
    parser.add_argument("--date-from", required=True, type=date.fromisoformat)
    parser.add_argument("--date-to", required=True, type=date.fromisoformat)
    parser.add_argument(
        "--buffer-km",
        type=float,
        default=5.0,
        help="radius (km) of the search AOI around the site's point -- not a facility boundary",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=3,
        help="number of lowest-provider-cloud-cover candidates to assess",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="assess and report only -- persist nothing"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()

    session = SessionLocal()
    try:
        site = MonitoringSiteRepository(session).get_by_slug(args.site_slug)
        if site is None:
            print(f"error: no monitoring site found with slug {args.site_slug!r}", file=sys.stderr)
            return 2

        report = run_quality_assessment(
            session,
            settings=settings,
            site=site,
            date_from=args.date_from,
            date_to=args.date_to,
            buffer_km=args.buffer_km,
            dry_run=args.dry_run,
            top_n=args.top_n,
        )
    except Exception as exc:
        print(f"error: quality assessment failed and was rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    print(json.dumps(report.to_dict(), indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
