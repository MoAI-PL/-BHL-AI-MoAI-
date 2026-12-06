"""T25: testy akceptacyjne, kryteria odbioru 3–5 (MASTER_PROMPT.md 8.9) na prawdziwym silniku i świeżej bazie demo.

Część A: silnik bez modelu (scenariusz 3.4 krok po kroku: plan bazowy → awaria → zgłoszenie szpitala).
Część B: ten sam scenariusz przez pętlę agenta z atrapą modelu (bez Ollamy), czyli to, co robi Air i `zapytaj`.
Testy z prawdziwym modelem i w IDE: scripts/offline_e2e.py (T24), scripts/eval_agent.py (T21), docs/TESTY.md.
"""
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pytest

from foodops.engine import api

ROOT = Path(__file__).resolve().parents[1]
NOW = "2026-12-05T14:32:00"
HOSPITAL = dict(recipient_id="R-SZP", qty=80, unit="porcje", product_group="sucha", due="2026-12-05T18:00:00",
                idempotency_key="akceptacja-szpital")


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("akceptacja")
    db = tmp / "foodops.db"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "reset_demo.py")], check=True, capture_output=True,
                   env={**os.environ, "FOODOPS_DB": str(db)})
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("FOODOPS_DB", str(db))
        mp.setenv("FOODOPS_NOW", NOW)
        mp.setenv("FOODOPS_REPORT_DIR", str(tmp / "reports"))
        mp.setenv("FOODOPS_BACKUP_DIR", str(tmp / "backups"))
        yield tmp


@pytest.fixture(autouse=True)
def _baza_demo(request, monkeypatch):
    """conftest.py ustawia każdemu testowi pustą bazę; testy scenariusza wracają do bazy demo modułu."""
    if "scenario" in request.fixturenames:
        tmp = request.getfixturevalue("demo")
        monkeypatch.setenv("FOODOPS_DB", str(tmp / "foodops.db"))
        monkeypatch.setenv("FOODOPS_NOW", NOW)
        monkeypatch.setenv("FOODOPS_REPORT_DIR", str(tmp / "reports"))


def _ch02(inv):
    return {x.lot.lot_id for x in inv.lots if x.lot.zone_id == "CH-02"}


def _capacities(db):
    import sqlite3
    with sqlite3.connect(db) as c:
        return dict(c.execute("SELECT vehicle_id, capacity_kg FROM vehicles"))


@pytest.fixture(scope="module")
def scenario(demo):
    """Scenariusz 3.4 na silniku: v1 bazowy, v2 po awarii CH-02, v3 po zgłoszeniu szpitala."""
    s = {"inv": api.get_inventory()}
    s["v1"] = api.compute_plan(12)
    s["save1"] = api.save_plan(s["v1"])
    s["event"] = api.record_event(kind="zone_failure", target_id="CH-02", by="operator", idempotency_key="akc-ch02")
    s["v2"] = api.compute_plan(12)
    s["save2"] = api.save_plan(s["v2"])
    s["request"] = api.record_request(**HOSPITAL)
    s["v3"] = api.compute_plan(12)
    s["save3"] = api.save_plan(s["v3"])
    s["reports"] = demo / "reports"
    return s


def _lines(plan):
    return [ln for t in plan.trips for ln in t.lines]


def _code(x):
    return getattr(x, "value", x)


# ------------------------------------------------------------------ kryterium 3
def test_k3_plan_bazowy_wydaje_partie_z_ch02(scenario):
    ch02 = _ch02(scenario["inv"])
    assert scenario["save1"].saved and scenario["save1"].version == 1
    assert {ln.lot_id for ln in _lines(scenario["v1"])} & ch02, "bez awarii CH-02 jest zwykłą chłodnią"


def test_k3_po_awarii_partie_z_ch02_znikaja_z_wydan_i_sa_wstrzymane(scenario):
    ch02 = _ch02(scenario["inv"])
    v2 = scenario["v2"]
    assert scenario["event"].saved and scenario["save2"].version == 2
    assert not {ln.lot_id for ln in _lines(v2)} & ch02
    assert not {p.lot_id for p in v2.picks} & ch02
    held = {h.lot_id: h for h in v2.holds}
    excluded = {e.lot_id for e in v2.exclusions}
    assert ch02 <= set(held) | excluded, ch02 - set(held) - excluded       # każda partia z CH-02 ma swój powód
    assert all(h.procedure_ref.startswith("PRC-CH-001") for h in held.values())
    assert all(h.measurements for h in held.values() if h.lot_id in ch02)  # z pomiarami temperatury


def test_k3_raport_wskazuje_procedure_i_wstrzymania(scenario):
    md = (scenario["reports"] / "plan_v2.md").read_text(encoding="utf-8")
    assert "PRC-CH-001" in md and "WSTRZYMANE" in md
    for h in scenario["v2"].holds:
        assert h.lot_id in md
    assert (scenario["reports"] / "plan_v2.json").exists()


# ------------------------------------------------------------------ kryterium 4
def test_k4_zgloszenie_szpitala_zmienia_przydzial_albo_ma_uzasadnienie(scenario):
    assert scenario["request"].saved
    rid = scenario["request"].record_id
    v3 = scenario["v3"]
    given = sum(ln.qty for ln in _lines(v3) if ln.request_id == rid)
    shortage = [s for s in v3.shortages if s.request_id == rid]
    assert given > 0 or shortage, "zgłoszenie musi być zrealizowane albo mieć brak z przyczyną"
    if shortage:
        assert shortage[0].reason_code and shortage[0].reason_text


def test_k4_porownanie_wersji_z_powodem(scenario):
    diff = scenario["save3"].diff
    assert diff is not None and (diff.from_version, diff.to_version) == (2, 3)
    assert diff.changes and all(c.reason for c in diff.changes)
    assert api.diff_plans(2, 3).changes == diff.changes
    md = (scenario["reports"] / "plan_v3.md").read_text(encoding="utf-8")
    assert "v2" in md


# ------------------------------------------------------------------ kryterium 5
def test_k5_brak_paliwa(scenario):
    codes = {s.request_id: _code(s.reason_code) for s in scenario["v3"].shortages}
    assert "BRAK_PALIWA" in codes.values()
    assert "R-SKL" not in {t.recipient_id for t in scenario["v3"].trips}


def test_k5_za_ciezki_ladunek_nie_przekracza_ladownosci(scenario, demo):
    caps = _capacities(demo / "foodops.db")
    for plan in (scenario["v1"], scenario["v2"], scenario["v3"]):
        for t in plan.trips:
            assert t.load_kg <= caps[t.vehicle_id] + 1e-9, (t.trip_id, t.load_kg)
    water = [t for t in scenario["v3"].trips if any(ln.request_id == "Z-009" for ln in t.lines)]
    assert len(water) >= 2, "woda (ok. 1380 kg) nie mieści się w jednym kursie V2 (1200 kg)"


def test_k5_brak_trasy_niepotwierdzone(scenario):
    v3 = scenario["v3"]
    assert "BRAK_TRASY" in {_code(u.reason_code) for u in v3.unconfirmed}
    assert "BRAK_TRASY" in {_code(s.reason_code) for s in v3.shortages}
    assert "R-SZK" not in {t.recipient_id for t in v3.trips}


def test_k5_powtorzony_zapis_niczego_nie_dubluje(scenario, demo):
    import sqlite3
    again = api.record_request(**HOSPITAL)
    assert again.duplicate and again.record_id == scenario["request"].record_id
    ev = api.record_event(kind="zone_failure", target_id="CH-02", by="operator", idempotency_key="akc-ch02")
    assert ev.duplicate and ev.record_id == scenario["event"].record_id
    with sqlite3.connect(demo / "foodops.db") as c:
        assert c.execute("SELECT COUNT(*) FROM requests WHERE recipient_id = 'R-SZP' AND qty = 80").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM events WHERE target_id = 'CH-02'").fetchone()[0] == 1


def test_k5_suma_wydan_nie_wieksza_niz_dostepny_zapas(scenario):
    free = {x.lot.lot_id: x.available_qty for x in scenario["inv"].lots}   # stan − rezerwacje (8.1)
    assert all(x.available_qty == x.lot.qty - x.reserved_qty for x in scenario["inv"].lots)
    for plan in (scenario["v1"], scenario["v2"], scenario["v3"]):
        used = defaultdict(float)
        for ln in _lines(plan):
            used[ln.lot_id] += ln.qty
        for lot, qty in used.items():
            assert qty <= free[lot] + 1e-9, (lot, qty, free[lot])
        assert not plan.violations


def test_k5_zapis_planu_nie_zmienia_stanu_magazynu(scenario):
    before = {x.lot.lot_id: x.lot.qty for x in scenario["inv"].lots}
    assert {x.lot.lot_id: x.lot.qty for x in api.get_inventory().lots} == before


# ------------------------------------------------------------------ to samo przez agenta (atrapa modelu)
@pytest.fixture
def fresh_demo(tmp_path, monkeypatch):
    db = tmp_path / "foodops.db"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "reset_demo.py")], check=True, capture_output=True,
                   env={**os.environ, "FOODOPS_DB": str(db)})
    monkeypatch.setenv("FOODOPS_DB", str(db))
    monkeypatch.setenv("FOODOPS_NOW", NOW)
    monkeypatch.setenv("FOODOPS_REPORT_DIR", str(tmp_path / "reports"))
    return tmp_path


def test_agent_scenariusz_3_4_z_atrapa_modelu(fresh_demo):
    from foodops.agent import loop
    from foodops.agent.tools import Session
    from test_petla_agenta import POLECENIE_1, ScriptedLLM, call, draft_from
    from foodops.llm.client import LLMReply

    s = Session()
    r1 = loop.run(POLECENIE_1, session=s, llm=ScriptedLLM(
        call("record_event", kind="zone_failure", target_id="CH-02"), call("compute_plan", horizon_h=12), draft_from,
        LLMReply(content="Gotowe.")))
    assert r1.saved and r1.plan.version == 1 and r1.plan.holds
    assert "Plan v1" in r1.text and "Wstrzymane do oceny" in r1.text and "PRC-CH-001" in r1.text

    p2 = ("Szpital zgłasza dodatkowe zapotrzebowanie na 80 porcji z grupy żywności suchej. Zapisz zgłoszenie, "
          "przelicz plan i pokaż, które wcześniejsze przydziały się zmieniły oraz dlaczego.")
    r2 = loop.run(p2, session=s, llm=ScriptedLLM(
        call("record_request", recipient_id="R-SZP", product_group="sucha", qty=80, unit="porcje")))
    assert r2.stop_reason == "missing_fields" and "termin" in r2.text.lower() and not r2.saved

    r3 = loop.run("Termin dostawy dla szpitala: dziś do 18:00.", session=s, llm=ScriptedLLM(
        call("record_request", recipient_id="R-SZP", product_group="sucha", qty=80, unit="porcje",
             due="2026-12-05T18:00:00"),
        call("compute_plan", horizon_h=12), draft_from, LLMReply(content="Przeliczone.")))
    assert any(x.startswith("zgłoszenie") for x in r3.saved) and r3.plan.version == 2
    assert r3.diff is not None and r3.diff.changes and "v1" in r3.text


def test_plan_w_czacie_czytelny_dla_pracownika(fresh_demo):
    """Czat (Air): najpierw skrót i decyzje, kursy w tabeli, bez kodów przyczyn i numerów partii;
    pełny format 4.2 zostaje w raporcie."""
    from foodops.agent import chat_view, render
    api.record_event(kind="zone_failure", target_id="CH-02", by="operator", idempotency_key="czat-ch02")
    plan = api.compute_plan(12)
    saved = api.save_plan(plan)
    plan = plan.model_copy(update={"version": saved.version})
    text = chat_view.render_plan_chat(plan, ctx=render.context_from_engine())
    order = [text.index(x) for x in ("W skrócie", "Do Twojej decyzji", "Czego nie dowieziemy", "Kursy", "Wstrzymane do oceny")]
    assert order == sorted(order)
    assert "| Kurs | Pojazd |" in text and "Szpital Miejski" in text and "PRC-CH-001" in text
    assert "[BRAK_" not in text and "L-JOG-" not in text and "LISTA KOMPLETACYJNA" not in text
    assert "Szkoła Podstawowa nr 3" in text.split("Do Twojej decyzji")[1].split("Czego nie")[0]
    assert "plan_v1.md" in text
    md = (fresh_demo / "reports" / "plan_v1.md").read_text(encoding="utf-8")
    assert "LISTA KOMPLETACYJNA" in md and "BRAK_TRASY" in md
