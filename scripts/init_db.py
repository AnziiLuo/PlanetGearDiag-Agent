"""Initialize the local database from the current SQLAlchemy models."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db.database import Base, engine
from db.schema_compat import ensure_report_language_column
import db.models  # noqa: F401


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    Base.metadata.create_all(bind=engine)
    ensure_report_language_column(engine)
    print("database initialized via create_all")


if __name__ == "__main__":
    main()
