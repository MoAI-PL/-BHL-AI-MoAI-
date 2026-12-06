"""FOODOPS_DEMO_SHIFT_H: scenariusz demo przesunięty w czasie daje ten sam plan, tylko o innych godzinach."""
from datetime import timedelta

from foodops.data_import.loader import ImportError, reset_demo
from foodops.db.connection import ROOT
from foodops.domain.models import EventKind
from foodops.engine import api

import pytest


def _plan(tmp_path, monkeypatch, now: str, shift: str):
    database = tmp_path / f"demo-{shift}.db"
    monkeypatch.setenv("FOODOPS_DB", str(database))
    monkeypatch.setenv("FOODOPS_NOW", now)
    monkeypatch.setenv("FOODOPS_DEMO_SHIFT_H", shift)
    reset_demo(ROOT / "data" / "demo", database)
    api.record_event(EventKind.ZONE_FAILURE, "CH-02", "test", f"awaria-{shift}")
    return api.compute_plan(12)


def test_przesuniety_scenariusz_daje_ten_sam_plan(tmp_path, monkeypatch):
    base = _plan(tmp_path, monkeypatch, "2026-12-05T14:32:00", "0")
    moved = _plan(tmp_path, monkeypatch, "2026-12-06T10:32:00", "20")
    hours = timedelta(hours=20)
    assert moved.data_as_of == base.data_as_of + hours
    assert [(t.vehicle_id, t.depart + hours, t.return_ + hours) for t in base.trips] == \
        [(t.vehicle_id, t.depart, t.return_) for t in moved.trips]
    assert len(moved.shortages) == len(base.shortages)
    assert len(moved.holds) == len(base.holds)
    assert sorted(h.lot_id for h in moved.holds) == sorted(h.lot_id for h in base.holds)


def test_zle_przesuniecie_to_czytelny_blad(tmp_path, monkeypatch):
    monkeypatch.setenv("FOODOPS_DEMO_SHIFT_H", "jutro")
    with pytest.raises(ImportError, match="FOODOPS_DEMO_SHIFT_H"):
        reset_demo(ROOT / "data" / "demo", tmp_path / "x.db")
