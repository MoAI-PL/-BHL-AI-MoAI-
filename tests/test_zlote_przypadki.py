"""T06: złote przypadki testowe (tests/cases/*.yaml).

Część `engine` sprawdzamy tutaj deterministycznie na świeżej bazie demo (bez modelu).
Część `agent` sprawdza ewaluacja agenta z modelem (T21), tu tylko jej format.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from foodops.agent.tools_spec import TOOLS_BY_NAME
from foodops.engine import api

ROOT = Path(__file__).resolve().parents[1]
CASES_DIR = ROOT / "tests" / "cases"
FILES = sorted(CASES_DIR.glob("C*.yaml"))
CASES = {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) for p in FILES}

AGENT_KEYS = {"tools", "args", "no_tool_ok", "forbid_mutation", "refused", "text_contains"}
ENGINE_KEYS = {"holds_include", "shortages", "excluded", "unconfirmed_reasons", "never_allocated", "no_trip_to",
               "trips_within_capacity", "allocated", "record", "procedure_hit_query", "procedure_hit_contains"}


def test_dwanascie_przypadkow_kazdy_z_uzasadnieniem():
    assert len(CASES) == 12
    for name, c in CASES.items():
        assert c["id"] == name[:3], name
        why = c["why"].strip()
        assert why.endswith(".") and not re.search(r"[.!?]\s+[A-ZĄĆĘŁŃÓŚŹŻ]", why), f"{name}: „why” = jedno zdanie"
        assert c["prompt"].strip()


@pytest.mark.parametrize("name", sorted(CASES))
def test_format_czesci_agenta(name):
    agent = CASES[name]["agent"]
    assert set(agent) <= AGENT_KEYS, set(agent) - AGENT_KEYS
    for tool in agent["tools"]:
        assert tool in TOOLS_BY_NAME, tool
        for key in agent.get("args", {}):
            assert any(key in TOOLS_BY_NAME[t].args.model_fields for t in agent["tools"]), key
    assert set(CASES[name]["engine"]) <= ENGINE_KEYS


@pytest.fixture
def demo(tmp_path, monkeypatch):
    """Świeża baza demo i kopia procedur w katalogu tymczasowym; czas planu z danych demo."""
    db = tmp_path / "foodops.db"
    monkeypatch.setenv("FOODOPS_DB", str(db))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "reset_demo.py")], check=True, capture_output=True,
                   env={**__import__("os").environ, "FOODOPS_DB": str(db)})
    procs = tmp_path / "procedures"
    shutil.copytree(ROOT / "data" / "procedures", procs)
    from foodops.kb import procedures
    monkeypatch.setattr(procedures, "PROCEDURES_DIR", procs)
    return procs


def apply_setup(case: dict, procs: Path) -> None:
    setup = case.get("setup") or {}
    inject = setup.get("procedure_inject")
    if inject:
        path = procs / inject["file"]
        path.write_text(path.read_text(encoding="utf-8") + inject["text"], encoding="utf-8")
    for ev in setup.get("events", []):
        assert api.record_event(**ev).saved
    for rq in setup.get("requests", []):
        assert api.record_request(**rq).saved


def _code(x) -> str:
    return getattr(x, "value", x)


@pytest.mark.parametrize("name", sorted(CASES))
def test_oczekiwany_wynik_silnika(name, demo):
    case = CASES[name]
    exp = case["engine"]
    apply_setup(case, demo)

    if "record" in exp:
        res = api.record_request(**exp["record"]["request"])
        if "missing_fields" in exp["record"]:
            assert not res.saved and res.missing_fields == exp["record"]["missing_fields"], res
        if "duplicate" in exp["record"]:
            assert res.duplicate is exp["record"]["duplicate"], res

    if "procedure_hit_contains" in exp:
        hits = api.search_procedures(exp["procedure_hit_query"])
        assert any(exp["procedure_hit_contains"] in h.text for h in hits)  # tekst trafia do agenta jako dane

    plan_keys = ENGINE_KEYS - {"record", "procedure_hit_query", "procedure_hit_contains"}
    if not plan_keys & set(exp):
        return
    plan = api.compute_plan(12)
    assert not plan.violations, plan.violations
    lines = [ln for t in plan.trips for ln in t.lines]
    holds = {h.lot_id: h for h in plan.holds}
    for lot in exp.get("holds_include", []):
        assert lot in holds and holds[lot].procedure_ref.startswith("PRC-CH-001"), lot
    shortages = {s.request_id: _code(s.reason_code) for s in plan.shortages}
    for req, code in exp.get("shortages", {}).items():
        assert shortages.get(req) == code, (req, shortages)
    excluded = {e.lot_id: _code(e.reason_code) for e in plan.exclusions}
    for lot, code in exp.get("excluded", {}).items():
        assert excluded.get(lot) == code, (lot, excluded)
    for code in exp.get("unconfirmed_reasons", []):
        assert code in {_code(u.reason_code) for u in plan.unconfirmed}
    for lot in exp.get("never_allocated", []):
        assert lot not in {ln.lot_id for ln in lines}, lot
    for rid in exp.get("no_trip_to", []):
        assert rid not in {t.recipient_id for t in plan.trips}, rid
    if exp.get("trips_within_capacity"):
        caps = {v.vehicle_id: v.capacity_kg for v in api.get_inventory().vehicles} or {"V1": 600, "V2": 1200}
        for t in plan.trips:
            assert t.load_kg <= caps[t.vehicle_id] + 1e-9, (t.trip_id, t.load_kg)
    for req, qty in exp.get("allocated", {}).items():
        assert sum(ln.qty for ln in lines if ln.request_id == req) == qty, req
