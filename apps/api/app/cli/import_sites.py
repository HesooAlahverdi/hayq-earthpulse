"""CLI importer for GeoJSON monitoring-site batches.

Usage:
    python -m app.cli.import_sites --file <path> --source-id <uuid> [--dry-run]

See docs/import-format.md for the expected GeoJSON shape and
docs/data-source-policy.md for how to register a data source first.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

from app.db.session import SessionLocal
from app.services.site_import import run_import


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.import_sites",
        description="Validate, and optionally import, a GeoJSON FeatureCollection of sites.",
    )
    parser.add_argument(
        "--file", required=True, type=Path, help="Path to a GeoJSON FeatureCollection"
    )
    parser.add_argument(
        "--source-id",
        required=True,
        help="UUID of an existing data_sources row this batch is attributed to",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Validate only -- make no database writes"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        source_id = uuid.UUID(args.source_id)
    except ValueError:
        print(f"error: --source-id is not a valid UUID: {args.source_id!r}", file=sys.stderr)
        return 2

    if not args.file.exists():
        print(f"error: file not found: {args.file}", file=sys.stderr)
        return 2

    session = SessionLocal()
    try:
        report = run_import(session, file_path=args.file, source_id=source_id, dry_run=args.dry_run)
    except Exception as exc:
        print(f"error: import failed and was rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()

    print(json.dumps(report.to_dict(), indent=2, default=str))

    return 1 if report.batch_status == "rejected" else 0


if __name__ == "__main__":
    raise SystemExit(main())
