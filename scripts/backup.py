"""Kopie zapasowe i dziennik (T22): kopia, lista, przywracanie, podgląd czarnej skrzynki."""
import argparse
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from foodops import audit, backup


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("kopia", help="zrób kopię teraz")
    commands.add_parser("lista", help="pokaż kopie i sprawdź sumy SHA-256")
    restore = commands.add_parser("przywroc", help="przywróć bazę (domyślnie z najnowszej poprawnej kopii)")
    restore.add_argument("plik", nargs="?", type=Path)
    log = commands.add_parser("dziennik", help="pokaż ostatnie wpisy czarnej skrzynki")
    log.add_argument("-n", type=int, default=30)
    args = parser.parse_args(argv)
    try:
        if args.command == "kopia":
            path = backup.create("reczna")
            if path is None:
                print("Brak bazy z danymi, nie ma czego kopiować. Uruchom scripts/reset_demo.py albo przywróć kopię.", file=sys.stderr)
                return 1
            print(f"Kopia: {path}")
        elif args.command == "lista":
            found = backup.list_backups()
            if not found:
                print(f"Brak kopii w {backup.backup_dir()}.")
            for path in found:
                print(f"{'OK ' if backup.verify(path) else 'ZŁA'}  {path}")
        elif args.command == "przywroc":
            source = backup.restore(args.plik)
            print(f"Przywrócono bazę z kopii {source}")
        else:
            for row in audit.entries(max(args.n, 1)):
                print(f"{row['ts']} · {row['actor']} · {row['kind']} · {row['name']} · "
                      f"{'ok' if row['ok'] else 'NIE'} · {row['summary']}")
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
