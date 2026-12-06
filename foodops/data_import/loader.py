"""Walidacja i import fikcyjnego eksportu WMS."""
import csv
from datetime import date, datetime, timedelta
import logging
from math import isfinite
from pathlib import Path
import sqlite3
from typing import Literal, Optional, get_args

from pydantic import BaseModel, ConfigDict, NaiveDatetime, ValidationError
import yaml

from foodops.db.connection import connect, setting
from foodops.domain import models


class ImportError(ValueError):
    """Czytelny błąd formatu lub spójności eksportu."""


class ExportMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    export_ts: NaiveDatetime
    warehouse: str
    demo: Literal[True]
    # T38: dane magazynu zamiast stałych w silniku; brak klucza => wartości magazynu „Północ”.
    procedura_awarii_chlodni: Optional[str] = None
    magazyn_id: Optional[str] = None


MAPPING_FILE = "mapowanie.yaml"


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


class FileMapping:
    """Tłumaczenie jednego pliku eksportu na nasz format (T38): kolumny, wartości, formaty dat."""

    def __init__(self, ours: str, export: str, model, columns: dict, values: dict, date_fmt: str, datetime_fmt: str):
        self.ours, self.export, self.model = ours, export, model
        self.fields = {(f.alias or n): n for n, f in model.model_fields.items()}
        unknown = set(columns) - set(self.fields)
        if unknown:
            raise ImportError(f"{MAPPING_FILE}, kolumny.{ours}: nieznane pola {', '.join(sorted(unknown))}")
        unknown = set(values) - set(self.fields)
        if unknown:
            raise ImportError(f"{MAPPING_FILE}, wartosci.{ours}: nieznane pola {', '.join(sorted(unknown))}")
        self.columns = {str(col): field for field, col in columns.items()}  # kolumna eksportu -> nasze pole
        self.values = {field: {str(k): v for k, v in (table or {}).items()} for field, table in values.items()}
        self.date_fmt, self.datetime_fmt = date_fmt, datetime_fmt

    def _kind(self, field: str):
        args = get_args(self.model.model_fields[self.fields[field]].annotation) or (
            self.model.model_fields[self.fields[field]].annotation,)
        return datetime if datetime in args else date if date in args else None

    def header(self, header: list[str]) -> list[str]:
        unknown = [col for col in header if col not in self.columns]
        if unknown:
            raise ImportError(f"{self.export}, wiersz 1: nieznana kolumna {', '.join(unknown)} (brak w {MAPPING_FILE})")
        return [self.columns[col] for col in header]

    def value(self, field: str, raw, location: str):
        if raw is None or isinstance(raw, str) and not raw.strip():
            return raw
        text = str(raw).strip()
        if field in self.values:
            if text not in self.values[field]:
                raise ImportError(f"{location}: nieznana wartość {text!r} w polu {field} (brak w {MAPPING_FILE})")
            return self.values[field][text]
        kind = self._kind(field)
        try:
            if kind is datetime and self.datetime_fmt:
                return datetime.strptime(text, self.datetime_fmt).isoformat()
            if kind is date and self.date_fmt:
                return datetime.strptime(text, self.date_fmt).date().isoformat()
        except ValueError:
            fmt = self.datetime_fmt if kind is datetime else self.date_fmt
            raise ImportError(f"{location}: {field} {text!r} nie pasuje do formatu {fmt!r}") from None
        return raw


def load_mapping(source: Path) -> Optional[dict]:
    """Odczytaj mapowanie.yaml magazynu; brak pliku => None (nasz format, jak przed T38)."""
    path = source / MAPPING_FILE
    if not path.exists():
        return None
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise ImportError(f"{MAPPING_FILE}: {error}") from error
    if not isinstance(raw, dict):
        raise ImportError(f"{MAPPING_FILE}: oczekiwano słownika")
    unknown = set(raw) - {"pliki", "kolumny", "wartosci", "format_daty", "format_daty_godziny"}
    if unknown:
        raise ImportError(f"{MAPPING_FILE}: nieznane klucze {', '.join(sorted(unknown))}")
    ours = {name for name, _ in SOURCES}
    for key in ("pliki", "kolumny", "wartosci"):
        section = raw.get(key) or {}
        if not isinstance(section, dict) or set(section) - ours:
            raise ImportError(f"{MAPPING_FILE}, {key}: nieznane pliki {', '.join(sorted(set(section) - ours))}"
                              if isinstance(section, dict) else f"{MAPPING_FILE}, {key}: oczekiwano słownika")
    date_fmt = raw.get("format_daty")
    datetime_fmt = raw.get("format_daty_godziny") or (f"{date_fmt} %H:%M" if date_fmt else None)
    out = {}
    for name, model in SOURCES:
        export = (raw.get("pliki") or {}).get(name, name)
        out[name] = FileMapping(name, export, model, (raw.get("kolumny") or {}).get(name) or {},
                                (raw.get("wartosci") or {}).get(name) or {}, date_fmt, datetime_fmt)
    return out


def records(path: Path, model, mapping: Optional[FileMapping] = None):
    """Rekordy pliku po walidacji modelem. Z mapowaniem (T38) kolumny i wartości są najpierw tłumaczone."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            if path.suffix == ".csv":
                reader = csv.DictReader(stream, strict=True)
                header = reader.fieldnames or []
                if len(set(header)) != len(header):
                    raise ImportError(f"{path.name}, wiersz 1: nieprawidłowy nagłówek CSV")
                ours = mapping.header(header) if mapping and mapping.columns else header
                allowed = {field.alias or name for name, field in model.model_fields.items()}
                required = {field.alias or name for name, field in model.model_fields.items() if field.is_required()}
                if len(set(ours)) != len(ours) or set(ours) - allowed or required - set(ours):
                    raise ImportError(f"{path.name}, wiersz 1: nieprawidłowy nagłówek CSV")
                for row in reader:
                    location = f"{path.name}, wiersz {reader.line_num}"
                    if None in row or None in row.values():
                        raise ImportError(f"{location}: liczba kolumn nie zgadza się z nagłówkiem")
                    values = {}
                    for col, field in zip(header, ours):
                        value = row[col].strip()
                        if value:
                            values[field] = mapping.value(field, value, location) if mapping else value
                    yield location, validate(model, values, location)
            else:
                rows = yaml.safe_load(stream)
                if not isinstance(rows, list):
                    raise ImportError(f"{path.name}: oczekiwano listy rekordów YAML")
                for number, row in enumerate(rows, 1):
                    location = f"{path.name}, rekord {number}"
                    if mapping and isinstance(row, dict):
                        if mapping.columns:
                            unknown = [key for key in row if key not in mapping.columns]
                            if unknown:
                                raise ImportError(f"{location}: nieznane pole {', '.join(map(str, unknown))} "
                                                  f"(brak w {MAPPING_FILE})")
                            row = {mapping.columns[key]: value for key, value in row.items()}
                        row = {key: mapping.value(key, value, location) for key, value in row.items()}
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


def _shift_hours() -> float:
    """FOODOPS_DEMO_SHIFT_H: o ile godzin przesunąć cały scenariusz demo (pokaz na żywo w innym dniu i godzinie).

    Pliki danych zostają bez zmian (testy i złote przypadki liczą na 5.12, 14:32); przesuwa się tylko to,
    co trafia do bazy. Puste lub 0 = bez przesunięcia.
    """
    raw = (setting("FOODOPS_DEMO_SHIFT_H") or "0").strip().replace(",", ".")
    try:
        hours = float(raw or 0)
    except ValueError as error:
        raise ImportError(f"FOODOPS_DEMO_SHIFT_H musi być liczbą godzin, np. 20 (jest: {raw})") from error
    if not isfinite(hours) or abs(hours) > 24 * 366:
        raise ImportError("FOODOPS_DEMO_SHIFT_H: podaj liczbę godzin z zakresu ±1 rok")
    return hours


def _when(annotation):
    """datetime / date z adnotacji pola (także Optional[...]); None dla innych typów."""
    kinds = (annotation, *get_args(annotation))
    if datetime in kinds:
        return datetime
    if date in kinds:
        return date
    return None


def _shift(model, row: dict, hours: float, days: int) -> dict:
    """Czasy przesunięte o `hours`, same daty (np. data ważności) o tyle dni, o ile przesunął się dzień scenariusza."""
    out = dict(row)
    for name, field in model.model_fields.items():
        key = field.alias or name
        value, kind = out.get(key), _when(field.annotation)
        if value in (None, "") or kind is None:
            continue
        if kind is datetime:
            out[key] = (datetime.fromisoformat(value) + timedelta(hours=hours)).isoformat()
        else:
            out[key] = (date.fromisoformat(value) + timedelta(days=days)).isoformat()
    return out


def reset_demo(source: Path, database: Path) -> None:
    meta_path = source / "meta.yaml"
    try:
        meta = validate(ExportMeta, yaml.safe_load(meta_path.read_text(encoding="utf-8-sig")), meta_path.name)
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise ImportError(f"{meta_path.name}: {error}") from error
    mapping = load_mapping(source)
    batches = [(Path(name).stem, list(records(source / (mapping[name].export if mapping else name), model,
                                              mapping[name] if mapping else None)))
               for name, model in SOURCES]
    hours = _shift_hours()
    if hours:
        exported = datetime.fromisoformat(meta["export_ts"])
        moved = exported + timedelta(hours=hours)
        days = (moved.date() - exported.date()).days
        meta = {**meta, "export_ts": moved.isoformat()}
        models_by_table = {Path(name).stem: model for name, model in SOURCES}
        batches = [(table, [(loc, _shift(models_by_table[table], row, hours, days)) for loc, row in rows])
                   for table, rows in batches]
    schema = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
    database.parent.mkdir(parents=True, exist_ok=True)
    _backup_around_reset(database, "przed-reset")
    with connect(database, writable=True) as db, db:
        db.executescript("BEGIN IMMEDIATE;\n" + schema.read_text(encoding="utf-8"))
        have = {row[1] for row in db.execute("PRAGMA table_info(export_meta)")}
        for column in ("cold_failure_procedure", "depot_id"):  # T38: baza sprzed T38 dostaje nowe kolumny
            if column not in have:
                db.execute(f"ALTER TABLE export_meta ADD COLUMN {column} TEXT")
        db.execute("DELETE FROM events")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='plan_versions' AND type='table'").fetchone():
            db.execute("DELETE FROM plan_versions")
        db.execute("DELETE FROM export_meta")
        for table, _ in reversed(batches):
            db.execute(f'DELETE FROM "{table}"')
        insert(db, "export_meta", {"id": 1, "export_ts": meta["export_ts"], "warehouse": meta["warehouse"],
                                   "demo": meta["demo"], "cold_failure_procedure": meta["procedura_awarii_chlodni"],
                                   "depot_id": meta["magazyn_id"]}, meta_path.name)
        for table, rows in batches:
            for location, row in rows:
                insert(db, table, row, location)
    _backup_around_reset(database, "po-reset")
