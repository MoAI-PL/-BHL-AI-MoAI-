"""Jedyne wejście do silnika Offline FoodOps (MASTER_PROMPT.md, sekcja 6.5).

Agent, ACP i CLI wołają WYŁĄCZNIE te funkcje. Sygnatury są kontraktem (T02);
każdą funkcję wypełnia dokładnie jedno zadanie (właściciel w docstringu).
Dopóki funkcja nie jest gotowa, rzuca NotImplementedYet z numerem zadania,
więc nikt nie robi własnych atrap.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from foodops.domain.models import (
    EventKind,
    InventoryResult,
    PlanDiff,
    PlanVersion,
    ProcedureHit,
    ProductGroup,
    RecordResult,
    SavePlanResult,
    Unit,
)


class NotImplementedYet(NotImplementedError):
    """Funkcja kontraktu jeszcze bez implementacji. Komunikat podaje zadanie-właściciela."""

    def __init__(self, func: str, task: str):
        self.func, self.task = func, task
        super().__init__(f"{func}: jeszcze niezaimplementowane (zadanie {task})")


def now() -> datetime:
    """Czas planu (8.1): FOODOPS_NOW z .env, a gdy puste, zegar systemowy. Właściciel: T13."""
    raise NotImplementedYet("now", "T13")


# ------------------------------------------------------------ odczyt zapasów

def get_inventory(
    product_id: Optional[str] = None,
    zone_id: Optional[str] = None,
    include_measurements: bool = False,
) -> InventoryResult:
    """Partie, ilości, rezerwacje, statusy, (opcjonalnie) pomiary i czas danych. Bez zmian stanu. Właściciel: T13."""
    raise NotImplementedYet("get_inventory", "T13")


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
    raise NotImplementedYet("record_event", "T18")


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
    raise NotImplementedYet("record_request", "T18")


# ------------------------------------------------------------ obliczenie planu

def compute_plan(horizon_h: float = 12) -> PlanVersion:
    """Projekt planu (kursy, kompletacja, wstrzymania, braki, niepotwierdzone) po walidacji 8.5.

    Nic nie zapisuje. Ustawia `draft_id` (np. skrót treści planu), po którym agent zapisuje projekt. Plan z naruszeniami ma niepuste `violations`. Właściciel: T15 (walidacja: T16).
    """
    raise NotImplementedYet("compute_plan", "T15")


# ------------------------------------------------------------ zapis i porównanie

def save_plan(plan: PlanVersion) -> SavePlanResult:
    """Zapis nowej wersji + różnice względem poprzedniej. Nie zmniejsza stanu magazynu (8.6).

    Plan z naruszeniami NIE jest zapisywany: saved=False i lista naruszeń. Właściciel: T16.
    """
    raise NotImplementedYet("save_plan", "T16")


def get_plan(version: Optional[int] = None) -> PlanVersion:
    """Zapisana wersja planu (domyślnie ostatnia). Właściciel: T16."""
    raise NotImplementedYet("get_plan", "T16")


def diff_plans(from_version: int, to_version: int) -> PlanDiff:
    """Lista zmian między wersjami: co, było → jest, powód. Właściciel: T16."""
    raise NotImplementedYet("diff_plans", "T16")
