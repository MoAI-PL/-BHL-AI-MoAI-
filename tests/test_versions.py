import pytest

from foodops.data_import.loader import reset_demo
from foodops.db.connection import ROOT
from datetime import timedelta

from foodops.domain.models import EventKind, ProductGroup, Unit
from foodops.engine import api


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "demo.db"
    monkeypatch.setenv("FOODOPS_DB", str(path))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    reset_demo(ROOT / "data/demo", path)
    return path


def test_versions_after_failure(database):
    inventory = api.get_inventory()
    initial = api.compute_plan()
    assert not initial.violations
    assert api.save_plan(initial).version == 1
    api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "test-awaria")
    assert not api.save_plan(initial).saved
    revised = api.compute_plan()
    result = api.save_plan(revised)
    assert result.version == 2
    assert api.get_inventory() == inventory
    assert api.get_plan(1).picks == initial.picks
    assert api.get_plan().picks == revised.picks
    assert result.diff == api.diff_plans(1, 2)
    assert any("L-JOG-0405" in c.what and "Awaria" in c.reason for c in result.diff.changes)
    assert all(c.reason and c.before != c.after for c in result.diff.changes)
    assert not api.diff_plans(2, 2).changes
    request = api.record_request("R-SZP", 80, Unit.PORCJE, api.now() + timedelta(hours=3),
                                 "pilne-test", product_group=ProductGroup.SUCHA)
    assert request.saved
    third = api.save_plan(api.compute_plan())
    assert third.version == 3
    assert any(request.record_id in change.what for change in third.diff.changes)
    assert api.get_inventory().lots == inventory.lots
    reset_demo(ROOT / "data/demo", database)
    with pytest.raises(ValueError, match="Brak zapisanych"):
        api.get_plan()


@pytest.mark.parametrize("damage,rule", [("picks", 1), ("overlap", 2), ("mass", 3), ("stock", 4)])
def test_refuses_invalid_plan(database, damage, rule):
    plan = api.compute_plan()
    if damage == "picks":
        plan.picks.pop()
    elif damage == "overlap":
        first, second = plan.trips[:2]
        assert first.vehicle_id == second.vehicle_id
        second.depart = first.depart
    elif damage == "mass":
        plan.trips[0].load_kg += 10
    else:
        plan.trips[0].lines[0].qty += 500
    result = api.save_plan(plan)
    assert not result.saved
    assert any(v.invariant == rule and v.message for v in result.violations)
    with pytest.raises(ValueError):
        api.get_plan()
