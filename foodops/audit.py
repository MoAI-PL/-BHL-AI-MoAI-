"""Czarna skrzynka (T22): tabela `audit_log`, do której można tylko dopisywać.

Co trafia do dziennika:
- każde wywołanie silnika (`foodops/engine/api.py`), więc także z CLI i ACP, z parametrami i skrótem wyniku;
- polecenia operatora, decyzje strażnika i odrzucone wywołania narzędzi (pętla agenta);
- zgoda operatora (`consent`, dla T12).

Tabela leży w bazie magazynu. Dziennik nigdy nie tworzy bazy (brak bazy => wpis tylko w logu)
i nigdy nie przerywa operacji: błąd zapisu wpisu kończy się ostrzeżeniem w logu.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime
from enum import Enum
import functools
import hashlib
import inspect
import json
import logging
from typing import Any, Callable, Optional

from pydantic import BaseModel

from foodops.db.connection import connect, database_path

log = logging.getLogger(__name__)

MAX_PARAMS_CHARS = 4000
MUTATING = {"record_event", "record_request", "save_plan"}  # kopia bazy przed zapisem i po nim

DDL = (
    """CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, actor TEXT NOT NULL,
        kind TEXT NOT NULL, name TEXT NOT NULL, params TEXT NOT NULL,
        ok INTEGER NOT NULL, summary TEXT NOT NULL, result_hash TEXT NOT NULL
    )""",
    """CREATE TRIGGER IF NOT EXISTS audit_log_bez_zmian BEFORE UPDATE ON audit_log
       BEGIN SELECT RAISE(ABORT, 'audit_log: tylko dopisywanie'); END""",
    """CREATE TRIGGER IF NOT EXISTS audit_log_bez_usuwania BEFORE DELETE ON audit_log
       BEGIN SELECT RAISE(ABORT, 'audit_log: tylko dopisywanie'); END""",
)

_actor: ContextVar[str] = ContextVar("foodops_actor", default="operator")


@contextmanager
def acting_as(name: str):
    """Wszystkie wpisy w tym bloku dostają podanego aktora."""
    token = _actor.set(name or "operator")
    try:
        yield
    finally:
        _actor.reset(token)


def _plain(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", by_alias=True)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return repr(value)


def _json(value: Any) -> str:
    return json.dumps(_plain(value), ensure_ascii=False, sort_keys=True)


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "…(skrócono)"


def _summary(result: Any) -> str:
    """Krótki opis wyniku dla człowieka; pełną treść identyfikuje `result_hash`."""
    if isinstance(result, BaseModel):
        parts = []
        for name in ("saved", "duplicate", "record_id", "version", "draft_id", "message", "missing_fields"):
            value = getattr(result, name, None)
            if value not in (None, "", [], False) or name == "saved" and value is False:
                parts.append(f"{name}={_plain(value)}")
        for name in ("lots", "trips", "picks", "holds", "shortages", "violations", "changes"):
            value = getattr(result, name, None)
            if isinstance(value, list):
                parts.append(f"{name}: {len(value)}")
        return _short("; ".join(parts) or type(result).__name__, 500)
    if isinstance(result, list):
        return f"wyników: {len(result)}"
    return _short(str(result), 500)


def record(kind: str, name: str, params: Any = None, result: Any = None, ok: bool = True,
           summary: Optional[str] = None, actor: Optional[str] = None) -> bool:
    """Dopisuje wpis. Zwraca False (i ostrzega w logu), gdy się nie udało; nigdy nie rzuca wyjątku."""
    try:
        database = database_path()
        if not database.is_file():
            log.warning("dziennik: brak bazy %s, wpis %s/%s tylko w logu", database, kind, name)
            return False
        row = (
            datetime.now().isoformat(timespec="milliseconds"), actor or _actor.get(), kind, name,
            _short(_json(params if params is not None else {}), MAX_PARAMS_CHARS), int(ok),
            _short(summary if summary is not None else _summary(result), 500),
            "" if result is None else hashlib.sha256(_json(result).encode()).hexdigest(),
        )
        with connect(database, writable=True) as db, db:
            for statement in DDL:
                db.execute(statement)
            db.execute("INSERT INTO audit_log (ts, actor, kind, name, params, ok, summary, result_hash) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
        return True
    except Exception as error:  # dziennik nie może zatrzymać pracy magazynu
        log.warning("dziennik: nie zapisano wpisu %s/%s: %s", kind, name, error)
        return False


def consent(name: str, granted: bool, params: Any = None, actor: Optional[str] = None) -> bool:
    """Zgoda albo odmowa operatora przed zapisem (T12)."""
    return record("zgoda", name, params, ok=granted, summary="zapisz" if granted else "odrzuć", actor=actor)


def entries(limit: int = 50) -> list[dict]:
    """Ostatnie wpisy, od najstarszego do najnowszego."""
    database = database_path()
    if not database.is_file():
        return []
    with connect(database) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='audit_log'").fetchone():
            return []
        rows = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(row) for row in reversed(rows)]


def audited(function: Callable) -> Callable:
    """Opakowanie funkcji silnika: kopia bazy przed zmianą stanu i wpis o każdym wywołaniu."""
    name = function.__name__
    signature = inspect.signature(function)

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        from foodops import backup

        try:
            params = dict(signature.bind(*args, **kwargs).arguments)
        except TypeError:
            params = {"args": args, "kwargs": kwargs}
        try:
            backup.ensure_periodic()
            if name in MUTATING:
                backup.before_change(name)
            result = function(*args, **kwargs)
        except Exception as error:
            record("narzedzie", name, params, ok=False, summary=f"{type(error).__name__}: {error}")
            raise
        record("narzedzie", name, params, result)
        if name in MUTATING and getattr(result, "saved", False) and not getattr(result, "duplicate", False):
            backup.after_change(name)  # po wpisie w dzienniku, więc kopia ma też ten wpis
        return result

    return wrapper
