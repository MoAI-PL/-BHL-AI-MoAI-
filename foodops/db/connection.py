"""Wspólna konfiguracja lokalnej bazy SQLite."""
from contextlib import contextmanager, closing
from pathlib import Path
import sqlite3

from dotenv import dotenv_values
from os import environ

ROOT = Path(__file__).resolve().parents[2]


def setting(name: str, default: str = "") -> str:
    return environ.get(name, dotenv_values(ROOT / ".env").get(name) or default)


def database_path() -> Path:
    return ROOT / (setting("FOODOPS_DB", "var/foodops.db") or "var/foodops.db")


@contextmanager
def connect(path: Path, *, writable: bool = False):
    mode = "rwc" if writable else "ro"
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode={mode}", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 5000")
        db.execute("PRAGMA foreign_keys = ON")
        if writable:
            db.execute("PRAGMA journal_mode = WAL")
        yield db
