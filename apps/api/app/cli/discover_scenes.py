"""CLI for satellite scene discovery against a configured STAC provider.

Usage:
    python -m app.cli.discover_scenes \\
        --site-slug artsvanik-tailings-storage-facility \\
        --collection sentinel-2-l2a \\
        --date-from YYYY-MM-DD \\
        --date-to YYYY-MM-DD \\
        --buffer-km 5 \\
        --cloud-cover-max 30 \\
        --dry-run

Drop --dry-run to persist discovered scene metadata. See
docs/satellite-catalog.md for the AOI-is-search-only disclaimer, the
provider-fallback behavior, and the report shape.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.repositories.monitoring_site import MonitoringSiteRepository
from app.services.scene_discovery import run_discovery


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.discover_scenes",
        description="Discover and (optionally) catalog satellite scene metadata for a site.",
    )
    parser.add_argument("--site-slug", required=True, help="slug of an existing monitoring site")
    parser.add_argument(
        "--collection", required=True, help="STAC collection id, e.g. sentinel-2-l2a"
    )
    parser.add_argument("--date-from", required=True, type=date.fromisoformat)
    parser.add_argument("--date-to", required=True, type=date.fromisoformat)
    parser.add_argument(
        "--buffer-km",
        type=float,
        default=5.0,
        help="radius (km) of the search AOI around the site's point -- not a facility boundary",
    )
    parser.add_argument("--cloud-cover-max", type=float, default=None)
    parser.add_argument(
        "--dry-run", action="store_true", help="query the provider only -- persist nothing"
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

        report = run_discovery(
            session,
            settings=settings,
            site=site,
            collection=args.collection,
            date_from=args.date_from,
            date_to=args.date_to,
            buffer_km=args.buffer_km,
            cloud_cover_max=args.cloud_cover_max,
            dry_run=args.dry_run,
        )
    except Exception as exc:
        print(f"error: scene discovery failed and was rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    print(json.dumps(report.to_dict(), indent=2, default=str))

    return 1 if report.status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
