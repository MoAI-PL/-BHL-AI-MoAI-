"""Kontrakt danych Offline FoodOps (MASTER_PROMPT.md, sekcja 6.3).

Jedno źródło prawdy dla silnika, agenta, ACP i CLI. Zmiany tylko osobnym PR-em
ogłoszonym zespołowi. Nazwy pól po angielsku, opisy i komunikaty po polsku.
"""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# ---------------------------------------------------------------- słowniki

class ProductGroup(str, Enum):
    SUCHA = "sucha"
    CHLODZONA = "chlodzona"
    MROZONA = "mrozona"


class Unit(str, Enum):
    SZT = "szt."
    OP = "op."
    KG = "kg"
    L = "l"
    PORCJE = "porcje"  # tylko w zgłoszeniach; przeliczane przez portions_per_unit (8.3)


class TransportRequirement(str, Enum):
    AMBIENT = "ambient"
    CHILLED = "chilled"
    FROZEN = "frozen"


class LotStatus(str, Enum):
    AVAILABLE = "available"
    HELD = "held"
    EXPIRED = "expired"


class ReadingSource(str, Enum):
    CZUJNIK = "czujnik"
    RECZNY = "pomiar ręczny"


class EventKind(str, Enum):
    ZONE_FAILURE = "zone_failure"
    VEHICLE_UNAVAILABLE = "vehicle_unavailable"
    ROUTE_CLOSED = "route_closed"


class PlanStatus(str, Enum):
    PROJEKT = "projekt"
    ZATWIERDZONY = "zatwierdzony"


class ReasonCode(str, Enum):
    """Kody przyczyn wstrzymań, wyłączeń i braków (8.8)."""
    BRAK_ZAPASU = "BRAK_ZAPASU"
    PRZETERMINOWANA = "PRZETERMINOWANA"
    WSTRZYMANA_AWARIA = "WSTRZYMANA_AWARIA"
    WARUNKI_PRZECHOWYWANIA = "WARUNKI_PRZECHOWYWANIA"
    BRAK_POJAZDU_CHLODZONEGO = "BRAK_POJAZDU_CHLODZONEGO"
    PRZEKROCZONA_LADOWNOSC = "PRZEKROCZONA_LADOWNOSC"
    BRAK_PALIWA = "BRAK_PALIWA"
    BRAK_CZASU_W_HORYZONCIE = "BRAK_CZASU_W_HORYZONCIE"
    BRAK_TRASY = "BRAK_TRASY"
    BRAK_PARAMETRU_POJAZDU = "BRAK_PARAMETRU_POJAZDU"


# ---------------------------------------------------------------- magazyn

class Product(_Model):
    product_id: str
    name: str
    group: ProductGroup
    unit: Unit
    unit_mass_kg: float = Field(gt=0, description="masa jednej jednostki w kg (ładowność, 8.4)")
    portions_per_unit: Optional[float] = Field(None, gt=0, description="porcje w jednostce (8.3)")
    storage_temp_min_c: float
    storage_temp_max_c: float
    transport_requirement: TransportRequirement


class Zone(_Model):
    zone_id: str = Field(description="np. CH-01, CH-02, SUCHY")
    type: str
    temp_min_c: Optional[float] = None
    temp_max_c: Optional[float] = None
    operational: bool = True


class Location(_Model):
    location_id: str = Field(description="np. CH-01/R03")
    zone_id: str
    rack: str


class Lot(_Model):
    lot_id: str
    product_id: str
    qty: float = Field(ge=0)
    unit: Unit
    best_before: date
    location_id: str
    zone_id: str
    status: LotStatus = LotStatus.AVAILABLE
    hold_reason: Optional[ReasonCode] = None


class Reservation(_Model):
    reservation_id: str
    lot_id: str
    qty: float = Field(gt=0)
    for_recipient_id: Optional[str] = None
    note: str = ""


class TemperatureReading(_Model):
    zone_id: str
    ts: datetime
    temp_c: float
    source: ReadingSource


# ---------------------------------------------------------------- odbiorcy i zgłoszenia

class Recipient(_Model):
    recipient_id: str
    name: str
    priority: int = Field(ge=1, description="1 = najwyższy")
    route_id: Optional[str] = None


class Request(_Model):
    request_id: str
    recipient_id: str
    product_id: Optional[str] = None
    product_group: Optional[ProductGroup] = None
    qty: float = Field(gt=0)
    unit: Unit
    priority: int = Field(ge=1)
    due: datetime
    created_at: datetime
    idempotency_key: str
    source_note: str = ""

    @model_validator(mode="after")
    def _product_or_group(self) -> "Request":
        if (self.product_id is None) == (self.product_group is None):
            raise ValueError("zgłoszenie musi mieć dokładnie jedno z pól: product_id albo product_group")
        return self


class Event(_Model):
    event_id: str
    kind: EventKind
    target_id: str = Field(description="strefa, pojazd albo trasa, której dotyczy zdarzenie")
    ts: datetime
    by: str
    note: str = ""
    idempotency_key: str


# ---------------------------------------------------------------- transport

class Vehicle(_Model):
    vehicle_id: str
    capacity_kg: Optional[float] = Field(None, gt=0)
    refrigerated: bool
    fuel_l: Optional[float] = Field(None, ge=0)
    fuel_reserve_l: Optional[float] = Field(None, ge=0)
    consumption_l_per_100km: Optional[float] = Field(None, gt=0)
    available_from: datetime
    available_to: datetime
    # Pola opcjonalne celowo: brak parametru => kurs „nie potwierdzono” (BRAK_PARAMETRU_POJAZDU), bez zgadywania.


class Route(_Model):
    route_id: str
    from_: str = Field(alias="from")
    to: str
    distance_km: float = Field(gt=0)
    drive_min: float = Field(gt=0)
    source: str = "lokalny wykaz"
    valid_as_of: date


# ---------------------------------------------------------------- plan

class AllocationLine(_Model):
    """Pozycja przydziału = pozycja listy kompletacyjnej (PickLine)."""
    request_id: str
    lot_id: str
    location_id: str
    qty: float = Field(gt=0)
    unit: Unit
    trip_id: Optional[str] = None


PickLine = AllocationLine


class Trip(_Model):
    trip_id: str
    vehicle_id: str
    recipient_id: str
    depart: datetime
    return_: datetime = Field(alias="return", description="powrót do magazynu (8.4)")
    load_kg: float = Field(ge=0)
    fuel_needed_l: float = Field(ge=0)
    lines: list[AllocationLine] = []


class Hold(_Model):
    lot_id: str
    reason_code: ReasonCode
    measurements: list[TemperatureReading] = []
    procedure_ref: Optional[str] = Field(None, description="np. PRC-CH-001 v1.2 §3")


class Shortage(_Model):
    request_id: str
    missing_qty: float = Field(gt=0)
    unit: Unit
    reason_code: ReasonCode
    reason_text: str


class Exclusion(_Model):
    """Partia wyłączona z planu (8.1): kod i opis."""
    lot_id: str
    reason_code: ReasonCode
    reason_text: str


class Unconfirmed(_Model):
    """Element „nie potwierdzono” (8.4): czego brakuje, bez zgadywania."""
    subject: str = Field(description="np. trasa Magazyn → Szkoła nr 3")
    missing: str = Field(description="nazwa brakującej informacji")
    reason_code: ReasonCode
    request_id: Optional[str] = None


class Violation(_Model):
    """Naruszenie niezmiennika planu (8.5)."""
    invariant: int = Field(ge=1, le=4)
    message: str
    refs: list[str] = []


class PlanVersion(_Model):
    version: Optional[int] = Field(None, description="nadawany przy zapisie (save_plan)")
    draft_id: Optional[str] = Field(None, description="identyfikator projektu z compute_plan; model podaje go do save_plan zamiast przepisywać plan")
    created_at: datetime
    data_as_of: datetime = Field(description="czas eksportu WMS")
    horizon_h: float = Field(gt=0)
    trips: list[Trip] = []
    picks: list[AllocationLine] = []
    holds: list[Hold] = []
    shortages: list[Shortage] = []
    exclusions: list[Exclusion] = []
    unconfirmed: list[Unconfirmed] = []
    violations: list[Violation] = Field([], description="niepuste => planu nie wolno zapisać")
    status: PlanStatus = PlanStatus.PROJEKT


class Change(_Model):
    what: str = Field(description="co się zmieniło: przydział, kurs, brak, wstrzymanie")
    before: Optional[str] = None
    after: Optional[str] = None
    reason: str


class PlanDiff(_Model):
    from_version: int
    to_version: int
    changes: list[Change] = []


# ---------------------------------------------------------------- wyniki narzędzi

class InventoryLot(_Model):
    lot: Lot
    reserved_qty: float = 0
    available_qty: float = Field(description="stan − rezerwacje (8.1)")


class InventoryResult(_Model):
    lots: list[InventoryLot]
    reservations: list[Reservation] = []
    measurements: list[TemperatureReading] = []
    data_as_of: datetime = Field(description="czas eksportu WMS")
    plan_now: datetime = Field(description="czas planu FOODOPS_NOW (8.1)")
    # Słowniki do czytelnego raportu (nazwy zamiast identyfikatorów, render 4.2). Opcjonalne, T13 je wypełnia.
    products: list[Product] = []
    recipients: list[Recipient] = []
    vehicles: list[Vehicle] = []
    routes: list[Route] = []
    requests: list[Request] = []


class ProcedureHit(_Model):
    procedure_id: str
    version: str
    section: str = Field(description="np. §3.1")
    text: str
    path: str = Field(description="bezwzględna ścieżka pliku")
    line: int = Field(ge=1)


class RecordResult(_Model):
    """Wynik record_event / record_request (8.7)."""
    saved: bool
    record_id: Optional[str] = None
    duplicate: bool = Field(False, description="ten sam idempotency_key: zwracamy pierwszy wynik, nic nie dublujemy")
    missing_fields: list[str] = []
    message: str = ""


class SavePlanResult(_Model):
    saved: bool
    version: Optional[int] = None
    diff: Optional[PlanDiff] = None
    violations: list[Violation] = []
