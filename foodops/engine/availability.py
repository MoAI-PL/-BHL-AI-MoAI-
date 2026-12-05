"""Kwalifikacja partii do planu i kolejność FEFO."""
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from foodops.domain.models import (
    Event, EventKind, Exclusion, Hold, InventoryLot, InventoryResult, LotStatus,
    Product, ProductGroup, ReasonCode, TemperatureReading, Zone,
)

COLD_FAILURE_PROCEDURE = "PRC-CH-001 v1.2 §3.1"  # domyślna, gdy meta.yaml magazynu jej nie podaje
DEFAULT_DEPOT = "MAG-PN"


def warehouse_settings(db) -> tuple[str, str]:
    """T38: procedura awarii chłodni i magazyn startowy tras z eksportu (meta.yaml); brak => wartości domyślne."""
    row = db.execute("SELECT * FROM export_meta WHERE id = 1").fetchone()
    data = dict(zip(row.keys(), row)) if row is not None and hasattr(row, "keys") else {}
    return data.get("cold_failure_procedure") or COLD_FAILURE_PROCEDURE, data.get("depot_id") or DEFAULT_DEPOT


@dataclass
class AvailabilityResult:
    eligible: list[InventoryLot]
    holds: list[Hold]
    exclusions: list[Exclusion]


def evaluate_availability(
    inventory: InventoryResult,
    products: Mapping[str, Product],
    zones: Mapping[str, Zone],
    events: Iterable[Event] = (),
    *,
    delivery_at: datetime | None = None,
    procedure: str = COLD_FAILURE_PROCEDURE,
) -> AvailabilityResult:
    """Oceń migawkę magazynu dla planu lub konkretnej dostawy, bez zapisu do bazy."""
    plan_now = inventory.plan_now
    valid_on = max(plan_now, delivery_at or plan_now).date()
    failed_zones = {
        event.target_id for event in events
        if event.kind == EventKind.ZONE_FAILURE and event.ts <= plan_now
    }
    readings: dict[str, list[TemperatureReading]] = defaultdict(list)
    for measurement in inventory.measurements:
        if measurement.ts <= plan_now:
            readings[measurement.zone_id].append(measurement)
    for history in readings.values():
        history.sort(key=lambda reading: (reading.ts, reading.source.value))

    eligible = []
    holds = []
    exclusions = []
    # ZAŁOŻENIE: remis FEFO rozstrzyga identyfikator partii.
    for item in sorted(inventory.lots, key=lambda row: (row.lot.best_before, row.lot.lot_id)):
        lot = item.lot
        history = readings.get(lot.zone_id, [])
        if lot.zone_id in failed_zones:
            code = ReasonCode.WSTRZYMANA_AWARIA
            holds.append(Hold(lot_id=lot.lot_id, reason_code=code, measurements=history,
                              procedure_ref=procedure))
            reason = f"Awaria strefy {lot.zone_id}. Partia wstrzymana do oceny."
        elif lot.status == LotStatus.HELD:
            code = lot.hold_reason or ReasonCode.WARUNKI_PRZECHOWYWANIA
            holds.append(Hold(lot_id=lot.lot_id, reason_code=code, measurements=history,
                              procedure_ref=procedure if code == ReasonCode.WSTRZYMANA_AWARIA else None))
            reason = "Partia wstrzymana do oceny."
        elif lot.status == LotStatus.EXPIRED or lot.best_before < valid_on:
            code = ReasonCode.PRZETERMINOWANA
            reason = f"Partia przeterminowana w dniu oceny {valid_on} (termin {lot.best_before})."
        else:
            reason = _storage_problem(products.get(lot.product_id), zones.get(lot.zone_id), history)
            code = ReasonCode.WARUNKI_PRZECHOWYWANIA
            if reason is None:
                qty = max(0, lot.qty - item.reserved_qty)
                if qty > 0:
                    eligible.append(InventoryLot(lot=lot, reserved_qty=item.reserved_qty, available_qty=qty))
                    continue
                code = ReasonCode.BRAK_ZAPASU
                reason = "Brak wolnego zapasu po uwzględnieniu rezerwacji."
        exclusions.append(Exclusion(lot_id=lot.lot_id, reason_code=code, reason_text=reason))
    return AvailabilityResult(eligible, holds, exclusions)


def _storage_problem(
    product: Product | None,
    zone: Zone | None,
    history: list[TemperatureReading],
) -> str | None:
    if product is None or zone is None:
        return "Brak danych produktu lub strefy potrzebnych do oceny przechowywania."
    if not zone.operational:
        return f"Strefa {zone.zone_id} jest nieoperacyjna."
    minimum = product.storage_temp_min_c
    maximum = product.storage_temp_max_c
    if minimum > maximum:
        return f"Nieprawidłowy zakres temperatur produktu {product.product_id}."
    if not history:
        if product.group in (ProductGroup.CHLODZONA, ProductGroup.MROZONA):
            return f"Brak pomiaru temperatury strefy {zone.zone_id} do czasu planu."
        return None
    # Przy kilku odczytach z tej samej chwili uwzględniamy każdy z nich.
    latest = history[-1].ts
    for measurement in reversed(history):
        if measurement.ts != latest:
            break
        if not minimum <= measurement.temp_c <= maximum:
            return (f"Pomiar strefy {zone.zone_id} z {latest:%Y-%m-%d %H:%M}: "
                    f"{measurement.temp_c:g} °C, dopuszczalny zakres {minimum:g}–{maximum:g} °C.")
    return None
