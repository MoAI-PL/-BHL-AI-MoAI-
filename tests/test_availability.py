from datetime import datetime, timedelta

import pytest

from foodops.data_import.loader import reset_demo
from foodops.db.connection import ROOT, connect
from foodops.domain.models import Event, Product, ReasonCode, TemperatureReading, Zone
from foodops.engine.api import get_inventory
from foodops.engine.availability import evaluate_availability


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    database = tmp_path / "demo.db"
    monkeypatch.setenv("FOODOPS_DB", str(database))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    reset_demo(ROOT / "data" / "demo", database)
    with connect(database) as db:
        products = {row["product_id"]: Product.model_validate(dict(row)) for row in db.execute("SELECT * FROM products")}
        zones = {row["zone_id"]: Zone.model_validate(dict(row)) for row in db.execute("SELECT * FROM zones")}
    return get_inventory(include_measurements=True), products, zones


def test_demo_uses_fefo_and_subtracts_reservations(snapshot):
    result = evaluate_availability(*snapshot)
    keys = [(row.lot.best_before, row.lot.lot_id) for row in result.eligible]
    assert keys == sorted(keys)
    assert any(row.lot.zone_id == "CH-02" for row in result.eligible)
    reserved = next(row for row in result.eligible if row.reserved_qty > 0)
    assert reserved.available_qty == reserved.lot.qty - reserved.reserved_qty
    assert {row.lot_id: row.reason_code for row in result.exclusions}["L-KRY-0101"] == ReasonCode.PRZETERMINOWANA


def test_missing_temperature_blocks_cold_products(snapshot):
    snapshot[0].measurements.clear()
    result = evaluate_availability(*snapshot)
    assert result.eligible
    assert all(snapshot[1][r.lot.product_id].group == "sucha" for r in result.eligible)
    assert any("pomiar" in x.reason_text.lower() for x in result.exclusions)


def test_failure_holds_every_lot_in_zone_without_changing_inventory(snapshot):
    inventory, _, _ = snapshot
    event = Event(event_id="AWARIA", kind="zone_failure", target_id="CH-02",
                  ts=inventory.plan_now, by="operator", idempotency_key="demo-awaria")
    result = evaluate_availability(*snapshot, events=[event])
    assert {hold.lot_id for hold in result.holds} == {
        row.lot.lot_id for row in inventory.lots if row.lot.zone_id == "CH-02"
    }
    assert all(hold.reason_code == ReasonCode.WSTRZYMANA_AWARIA for hold in result.holds)
    assert all(hold.measurements and hold.procedure_ref == "PRC-CH-001 v1.2 §3.1" for hold in result.holds)
    assert all(row.lot.zone_id != "CH-02" for row in result.eligible)
    assert get_inventory(include_measurements=True) == inventory


def test_latest_recorded_temperature_and_delivery_date(snapshot):
    inventory, _, _ = snapshot
    now = inventory.plan_now
    old = TemperatureReading(zone_id="CH-02", ts=now - timedelta(minutes=2), temp_c=8, source="czujnik")
    latest = TemperatureReading(zone_id="CH-02", ts=now, temp_c=3.9, source="pomiar ręczny")
    future = TemperatureReading(zone_id="CH-02", ts=now + timedelta(minutes=1), temp_c=8, source="czujnik")
    inventory.measurements.extend([future, latest, old])
    baseline = evaluate_availability(*snapshot)
    picked = next(row for row in baseline.eligible if row.lot.zone_id == "CH-02")
    delivery = datetime.combine(picked.lot.best_before + timedelta(days=1), datetime.min.time())
    later = evaluate_availability(*snapshot, delivery_at=delivery)
    assert {row.lot_id: row.reason_code for row in later.exclusions}[picked.lot.lot_id] == ReasonCode.PRZETERMINOWANA
    latest.temp_c = 8
    hot = evaluate_availability(*snapshot)
    assert {row.lot_id: row.reason_code for row in hot.exclusions}[picked.lot.lot_id] == ReasonCode.WARUNKI_PRZECHOWYWANIA
