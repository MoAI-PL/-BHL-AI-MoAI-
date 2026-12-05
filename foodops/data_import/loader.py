"""Walidacja i import fikcyjnego eksportu WMS."""
import csv
from datetime import datetime
import logging
from math import isfinite
from pathlib import Path
import sqlite3
from typing import Literal

from pydantic import BaseModel, ConfigDict, NaiveDatetime, ValidationError
import yaml

from foodops.db.connection import connect
from foodops.domain import models


class ImportError(ValueError):
    """Czytelny błąd formatu lub spójności eksportu."""


class ExportMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    export_ts: NaiveDatetime
    warehouse: str
    demo: Literal[True]


SOURCES = (
    ("products.csv", models.Product),
    ("zones.csv", models.Zone),
    ("locations.csv", models.Location),
    ("lots.csv", models.Lot),
    ("routes.csv", models.Route),
    ("recipients.yaml", models.Recipient),
    ("reservations.csv", models.Reservation),
    ("temperatures.csv", models.TemperatureReading),
    ("requests.yaml", models.Request),
    ("vehicles.yaml", models.Vehicle),
)


def validate(model, row, location):
    try:
        record = model.model_validate(row)
        for field, value in record:
            if isinstance(value, datetime) and value.utcoffset() is not None:
                raise ValueError(f"{field}: podaj czas lokalny bez strefy")
            if isinstance(value, float) and not isfinite(value):
                raise ValueError(f"{field}: podaj skończoną liczbę")
        return record.model_dump(mode="json", by_alias=True)
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(map(str, item['loc'])) or 'rekord'}: {item['msg']}"
            for item in error.errors()
        )
        raise ImportError(f"{location}: {details}") from error
    except ValueError as error:
        raise ImportError(f"{location}: {error}") from error


def records(path: Path, model):
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            if path.suffix == ".csv":
                reader = csv.DictReader(stream, strict=True)
                header = reader.fieldnames or []
                allowed = {field.alias or name for name, field in model.model_fields.items()}
                required = {field.alias or name for name, field in model.model_fields.items() if field.is_required()}
                if len(set(header)) != len(header) or set(header) - allowed or required - set(header):
                    raise ImportError(f"{path.name}, wiersz 1: nieprawidłowy nagłówek CSV")
                for row in reader:
                    location = f"{path.name}, wiersz {reader.line_num}"
                    if None in row or None in row.values():
                        raise ImportError(f"{location}: liczba kolumn nie zgadza się z nagłówkiem")
                    values = {key: value.strip() for key, value in row.items() if value.strip()}
                    yield location, validate(model, values, location)
            else:
                rows = yaml.safe_load(stream)
                if not isinstance(rows, list):
                    raise ImportError(f"{path.name}: oczekiwano listy rekordów YAML")
                for number, row in enumerate(rows, 1):
                    location = f"{path.name}, rekord {number}"
                    yield location, validate(model, row, location)
    except (OSError, UnicodeError, yaml.YAMLError, csv.Error) as error:
        raise ImportError(f"{path.name}: {error}") from error


def insert(db, table, row, location):
    if table == "lots":
        product = db.execute("SELECT unit FROM products WHERE product_id = ?", (row["product_id"],)).fetchone()
        if product and product["unit"] != row["unit"]:
            raise ImportError(f"{location}: jednostka partii różni się od jednostki produktu")
    columns = ", ".join(f'"{key}"' for key in row)
    placeholders = ", ".join("?" for _ in row)
    try:
        db.execute(f'INSERT INTO "{table}" ({columns}) VALUES ({placeholders})', tuple(row.values()))
    except sqlite3.IntegrityError as error:
        raise ImportError(f"{location}: niespójny rekord ({error})") from error


def _backup_around_reset(database: Path, reason: str) -> None:
    """Kopia przed zastąpieniem danych i po nim (T22). Reset naprawia też uszkodzoną bazę, więc błąd kopii
    go nie blokuje."""
    from foodops import backup

    try:
        backup.create(reason, database)
    except (OSError, sqlite3.Error) as error:
        logging.getLogger(__name__).warning("nie udało się skopiować bazy (%s): %s", reason, error)


def reset_demo(source: Path, database: Path) -> None:
    meta_path = source / "meta.yaml"
    try:
        meta = validate(ExportMeta, yaml.safe_load(meta_path.read_text(encoding="utf-8-sig")), meta_path.name)
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise ImportError(f"{meta_path.name}: {error}") from error
    batches = [(Path(name).stem, list(records(source / name, model))) for name, model in SOURCES]
    schema = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
    database.parent.mkdir(parents=True, exist_ok=True)
    _backup_around_reset(database, "przed-reset")
    with connect(database, writable=True) as db, db:
        db.executescript("BEGIN IMMEDIATE;\n" + schema.read_text(encoding="utf-8"))
        db.execute("DELETE FROM events")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='plan_versions' AND type='table'").fetchone():
            db.execute("DELETE FROM plan_versions")
        db.execute("DELETE FROM export_meta")
        for table, _ in reversed(batches):
            db.execute(f'DELETE FROM "{table}"')
        insert(db, "export_meta", {"id": 1, **meta}, meta_path.name)
        for table, rows in batches:
            for location, row in rows:
                insert(db, table, row, location)
    _backup_around_reset(database, "po-reset")
