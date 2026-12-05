from collections import defaultdict
from contextlib import closing
import sqlite3

import pytest

from foodops.data_import.loader import reset_demo
from foodops.db.connection import ROOT
from foodops.engine.api import compute_plan, get_inventory


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "demo.db"
    monkeypatch.setenv("FOODOPS_DB", str(path))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    reset_demo(ROOT / "data/demo", path)
    with closing(sqlite3.connect(path)) as db:
        yield db


def test_demo_conserves_stock_capacity_and_vehicle_time(database):
    before = get_inventory()
    plan = compute_plan()
    assert plan.picks and plan.trips and plan.draft_id
    assert plan == compute_plan()
    assert before == get_inventory()
    assert any(u.reason_code == "BRAK_TRASY" for u in plan.unconfirmed)
    allocated = defaultdict(float)
    last_return = {}
    fuel = defaultdict(float)
    for trip in plan.trips:
        capacity, refrigerated, tank, reserve = database.execute(
            "SELECT capacity_kg, refrigerated, fuel_l, fuel_reserve_l FROM vehicles WHERE vehicle_id=?",
            (trip.vehicle_id,)).fetchone()
        assert trip.load_kg <= capacity
        assert trip.depart >= last_return.get(trip.vehicle_id, plan.created_at)
        last_return[trip.vehicle_id] = trip.return_
        fuel[trip.vehicle_id] += trip.fuel_needed_l
        assert fuel[trip.vehicle_id] <= tank - reserve
        for line in trip.lines:
            allocated[line.lot_id] += line.qty
            requirement, = database.execute(
                "SELECT transport_requirement FROM lots JOIN products USING(product_id) WHERE lot_id=?",
                (line.lot_id,)).fetchone()
            assert requirement == "ambient" or refrigerated
    assert all(allocated[row.lot.lot_id] <= row.available_qty for row in before.lots)


@pytest.mark.parametrize(("change", "code"), [
    ("fuel_l=fuel_reserve_l", "BRAK_PALIWA"),
    ("capacity_kg=0.1", "PRZEKROCZONA_LADOWNOSC"),
    ("refrigerated=0", "BRAK_POJAZDU_CHLODZONEGO"),
    ("fuel_l=NULL", "BRAK_PARAMETRU_POJAZDU"),
])
def test_unavailable_transport_does_not_consume_stock(database, change, code):
    with database:
        database.execute("DELETE FROM requests WHERE request_id != 'Z-001'")
        database.execute("UPDATE vehicles SET " + change)
    plan = compute_plan()
    assert plan.trips == plan.picks == []
    assert [(s.missing_qty, s.reason_code) for s in plan.shortages] == [(40, code)]
    if code == "BRAK_PARAMETRU_POJAZDU":
        assert plan.unconfirmed[0].missing == "fuel_l"


def test_split_load_across_return_trips(database):
    with database:
        database.execute("DELETE FROM requests WHERE request_id != 'Z-001'")
        database.execute("UPDATE vehicles SET capacity_kg=8, fuel_l=100 WHERE refrigerated")
    plan = compute_plan()
    # Jedno opakowanie z eksportu waży 0,42 kg: 8 kg mieści 19 opakowań.
    assert [sum(line.qty for line in trip.lines) for trip in plan.trips] == [19, 19, 2]
    assert plan.trips[1].depart >= plan.trips[0].return_
    assert sum(line.qty for line in plan.picks) == 40
    assert not plan.shortages


def test_route_from_other_warehouse_is_unconfirmed(database):
    with database:
        database.execute("""UPDATE routes SET "from"='INNY' WHERE route_id='RT-SZP'""")
    plan = compute_plan()
    assert all(trip.recipient_id != "R-SZP" for trip in plan.trips)
    assert any(u.request_id == "Z-001" and u.reason_code == "BRAK_TRASY" for u in plan.unconfirmed)


def test_failure_reallocates_stock_and_reports_partial_request(database):
    baseline = compute_plan()
    assert any(line.lot_id == "L-JOG-0405" for line in baseline.picks)
    with database:
        database.execute("""INSERT INTO events VALUES
            ('E1','zone_failure','CH-02','2026-12-05T14:00:00','operator','','e1')""")
    updated = compute_plan()
    assert updated.draft_id != baseline.draft_id
    assert [(p.lot_id, p.qty) for p in updated.picks if p.request_id == "Z-001"] == [("L-JOG-0412", 40)]
    assert [(s.missing_qty, s.reason_code) for s in updated.shortages if s.request_id == "Z-002"] == [(4, "BRAK_ZAPASU")]


def test_priority_and_whole_portions(database):
    with database:
        database.execute("DELETE FROM requests WHERE request_id NOT IN ('Z-001', 'Z-002')")
        database.execute("""UPDATE requests SET product_id=NULL, product_group='sucha',
            unit='porcje', qty=12, priority=1 WHERE request_id='Z-002'""")
        database.execute("UPDATE requests SET priority=2 WHERE request_id='Z-001'")
    plan = compute_plan()
    assert plan.picks[0].request_id == "Z-002"
    portions = 0
    for line in plan.picks:
        if line.request_id == "Z-002":
            factor, = database.execute("""SELECT portions_per_unit FROM lots JOIN products USING(product_id)
                WHERE lot_id=?""", (line.lot_id,)).fetchone()
            assert line.qty.is_integer()
            portions += line.qty * factor
    assert 12 <= portions < 12 + factor
