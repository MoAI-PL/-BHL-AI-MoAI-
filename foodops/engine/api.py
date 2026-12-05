"""Jedyne wejście do silnika Offline FoodOps (MASTER_PROMPT.md, sekcja 6.5).

Agent, ACP i CLI wołają WYŁĄCZNIE te funkcje. Sygnatury są kontraktem (T02);
każdą funkcję wypełnia dokładnie jedno zadanie (właściciel w docstringu).
Dopóki funkcja nie jest gotowa, rzuca NotImplementedYet z numerem zadania,
więc nikt nie robi własnych atrap.
"""
from __future__ import annotations

from datetime import datetime
import sqlite3
from typing import Optional

from foodops.db.connection import connect, database_path, setting
from foodops.domain.models import (
    EventKind,
    InventoryLot,
    InventoryResult,
    Lot,
    PlanDiff,
    PlanVersion,
    ProcedureHit,
    ProductGroup,
    RecordResult,
    Reservation,
    SavePlanResult,
    TemperatureReading,
    Unit,
)


class NotImplementedYet(NotImplementedError):
    """Funkcja kontraktu jeszcze bez implementacji. Komunikat podaje zadanie-właściciela."""

    def __init__(self, func: str, task: str):
        self.func, self.task = func, task
        super().__init__(f"{func}: jeszcze niezaimplementowane (zadanie {task})")


def now() -> datetime:
    """Czas planu (8.1): FOODOPS_NOW z .env, a gdy puste, zegar systemowy. Właściciel: T13."""
    value = setting("FOODOPS_NOW").strip()
    if not value:
        return datetime.now()
    try:
        result = datetime.fromisoformat(value)
        if result.utcoffset() is not None or len(value) <= 10:
            raise ValueError
    except ValueError as error:
        raise ValueError("FOODOPS_NOW musi zawierać datę i czas lokalny bez strefy, np. 2026-12-05T14:32:00") from error
    return result


# ------------------------------------------------------------ odczyt zapasów

def get_inventory(
    product_id: Optional[str] = None,
    zone_id: Optional[str] = None,
    include_measurements: bool = False,
) -> InventoryResult:
    """Partie, ilości, rezerwacje, statusy, (opcjonalnie) pomiary i czas danych. Bez zmian stanu. Właściciel: T13."""
    filters = []
    params = []
    for column, value in (("product_id", product_id), ("zone_id", zone_id)):
        if value is not None:
            filters.append(f"l.{column} = ?")
            params.append(value)
    where = f" WHERE {' AND '.join(filters)}" if filters else ""
    database = database_path()
    if not database.is_file():
        raise FileNotFoundError(f"Brak bazy {database}. Uruchom scripts/reset_demo.py.")
    with connect(database) as db, db:
        db.execute("BEGIN")
        try:
            meta = db.execute("SELECT export_ts FROM export_meta WHERE id = 1").fetchone()
        except sqlite3.OperationalError as error:
            if "no such table: export_meta" not in str(error):
                raise
            raise ValueError("Baza nie zawiera eksportu. Uruchom scripts/reset_demo.py.") from error
        if meta is None:
            raise ValueError("Baza nie zawiera eksportu. Uruchom scripts/reset_demo.py.")
        lots = [Lot.model_validate(dict(row)) for row in db.execute(
            "SELECT l.* FROM lots l" + where + " ORDER BY l.lot_id", params
        )]
        reservations = [Reservation.model_validate(dict(row)) for row in db.execute(
            "SELECT r.* FROM reservations r JOIN lots l ON l.lot_id = r.lot_id"
            + where + " ORDER BY r.reservation_id", params
        )]
        measurements = []
        if include_measurements:
            query = "SELECT t.* FROM temperatures t"
            measurement_params = []
            if zone_id is not None:
                query += " WHERE t.zone_id = ?"
                measurement_params = [zone_id]
            elif product_id is not None:
                query += " WHERE t.zone_id IN (SELECT zone_id FROM lots WHERE product_id = ?)"
                measurement_params = [product_id]
            measurements = [TemperatureReading.model_validate(dict(row)) for row in db.execute(
                query + " ORDER BY t.zone_id, t.ts, t.source", measurement_params
            )]
        # Słowniki do raportu 4.2: nazwy odbiorców, produktów i pojazdów zamiast identyfikatorów (T37).
        from foodops.domain import models as _m

        def table(name: str, key: str, model):
            return [model.model_validate(dict(row)) for row in db.execute(f'SELECT * FROM "{name}" ORDER BY "{key}"')]

        dictionaries = {
            "products": table("products", "product_id", _m.Product),
            "recipients": table("recipients", "recipient_id", _m.Recipient),
            "vehicles": table("vehicles", "vehicle_id", _m.Vehicle),
            "routes": table("routes", "route_id", _m.Route),
            "requests": table("requests", "request_id", _m.Request),
        }
    reserved = {}
    for reservation in reservations:
        reserved[reservation.lot_id] = reserved.get(reservation.lot_id, 0) + reservation.qty
    return InventoryResult(
        lots=[
            InventoryLot(lot=lot, reserved_qty=reserved.get(lot.lot_id, 0),
                         available_qty=max(0, lot.qty - reserved.get(lot.lot_id, 0)))
            for lot in lots
        ],
        reservations=reservations,
        measurements=measurements,
        data_as_of=meta["export_ts"],
        plan_now=now(),
        **dictionaries,
    )


# ------------------------------------------------------------ procedury

def search_procedures(query: str, procedure_id: Optional[str] = None) -> list[ProcedureHit]:
    """Fragmenty procedur (FTS5) z ID, wersją, sekcją, ścieżką i linią. Bez zmian stanu. Właściciel: T17."""
    from foodops.kb.procedures import search_procedures as _search

    return _search(query, procedure_id)


# ------------------------------------------------------------ zapis zdarzeń i zgłoszeń

def record_event(
    kind: Optional[EventKind],
    target_id: Optional[str],
    by: Optional[str],
    idempotency_key: str,
    ts: Optional[datetime] = None,
    note: str = "",
) -> RecordResult:
    """Zapis zdarzenia (awaria strefy, niedostępny pojazd, zamknięta trasa).

    Brak danych zmieniających wynik => RecordResult(saved=False, missing_fields=[...]).
    Ten sam idempotency_key => ten sam wynik, duplicate=True, nic nie dubluje (8.7). Właściciel: T18.
    """
    from foodops.engine import events

    return events.record_event(database_path(), now(), kind, target_id, by, idempotency_key, ts, note)


def record_request(
    recipient_id: Optional[str],
    qty: Optional[float],
    unit: Optional[Unit],
    due: Optional[datetime],
    idempotency_key: str,
    product_id: Optional[str] = None,
    product_group: Optional[ProductGroup] = None,
    priority: Optional[int] = None,
    note: str = "",
) -> RecordResult:
    """Zapis zgłoszenia odbiorcy. Dokładnie jedno z product_id / product_group.

    Brak danych => missing_fields; priorytet domyślnie z odbiorcy; idempotencja jak w record_event. Właściciel: T18.
    """
    from foodops.engine import events

    return events.record_request(database_path(), now(), recipient_id, qty, unit, due, idempotency_key,
                                 product_id, product_group, priority, note)


# ------------------------------------------------------------ obliczenie planu

def compute_plan(horizon_h: float = 12) -> PlanVersion:
    """Projekt planu (kursy, kompletacja, wstrzymania, braki, niepotwierdzone) po walidacji 8.5.

    Nic nie zapisuje. Ustawia `draft_id` (np. skrót treści planu), po którym agent zapisuje projekt. Plan z naruszeniami ma niepuste `violations`. Właściciel: T15 (walidacja: T16).
    """
    from foodops.engine.allocation import build_plan
    from foodops.engine.validate import validate_plan
    plan = build_plan(horizon_h, now())
    with connect(database_path()) as db:
        db.execute("BEGIN")
        plan.violations = validate_plan(plan, db, plan.created_at)
    return plan


# ------------------------------------------------------------ zapis i porównanie

def save_plan(plan: PlanVersion) -> SavePlanResult:
    """Zapis nowej wersji + różnice względem poprzedniej. Nie zmniejsza stanu magazynu (8.6).

    Plan z naruszeniami NIE jest zapisywany: saved=False i lista naruszeń. Właściciel: T16.
    """
    from foodops.engine import versions
    return versions.save_plan(plan, now())


def get_plan(version: Optional[int] = None) -> PlanVersion:
    """Zapisana wersja planu (domyślnie ostatnia). Właściciel: T16."""
    from foodops.engine import versions
    return versions.get_plan(version)


def diff_plans(from_version: int, to_version: int) -> PlanDiff:
    """Lista zmian między wersjami: co, było → jest, powód. Właściciel: T16."""
    from foodops.engine import versions
    return versions.diff_plans(from_version, to_version)


# ------------------------------------------------------------ czarna skrzynka i kopie (T22)

# Każda funkcja kontraktu zostawia wpis w `audit_log`; przed zapisami robiona jest kopia bazy.
# Opakowujemy tutaj, na końcu pliku, więc obejmuje to CLI, agenta i ACP bez zmian w samych funkcjach.
from foodops.audit import audited as _audited

for _name in ("get_inventory", "search_procedures", "record_event", "record_request",
              "compute_plan", "save_plan", "get_plan", "diff_plans"):
    globals()[_name] = _audited(globals()[_name])
