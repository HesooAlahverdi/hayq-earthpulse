"""One-time, explicitly authorized import of the Artsvanik Tailings Storage
Facility. See app/services/artsvanik_import.py for what this does and why.

Usage:
    python -m app.cli.import_artsvanik
"""

from __future__ import annotations

import json

from app.db.session import SessionLocal
from app.services.artsvanik_import import ArtsvanikImportResult, import_artsvanik


def main() -> int:
    session = SessionLocal()
    try:
        result: ArtsvanikImportResult = import_artsvanik(session)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    print(json.dumps(result.__dict__, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
