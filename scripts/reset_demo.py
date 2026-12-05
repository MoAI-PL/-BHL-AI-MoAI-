"""Wczytaj dane demonstracyjne do lokalnej bazy."""
import argparse
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from foodops.data_import.loader import ImportError, reset_demo
from foodops.db.connection import database_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data" / "demo")
    parser.add_argument("--db", type=Path, default=database_path())
    args = parser.parse_args()
    try:
        reset_demo(args.source, args.db)
    except (ImportError, OSError, sqlite3.Error) as error:
        print(f"Nie wczytano danych DEMO: {error}", file=sys.stderr)
        return 1
    print(f"Wczytano dane DEMO do {args.db}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
