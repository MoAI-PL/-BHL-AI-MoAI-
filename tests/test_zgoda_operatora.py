"""T12: zgoda operatora w Air przed zapisem zdarzenia, zgłoszenia i wersji planu."""
import asyncio
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from acp import schema as s

from foodops.acp import permission
from foodops.agent import loop as agent_loop
from foodops.agent.tools import Session, change_preview, execute
from test_acp_bridge import _agent, _turn
from test_petla_agenta import POLECENIE_1, ScriptedLLM, call, draft_from, engine, sample_plan  # noqa: F401
from foodops.llm.client import LLMReply

ROOT = Path(__file__).resolve().parents[1]


def test_zapisz_i_odrzuc_w_ide(monkeypatch, engine):
    """Polecenie 1: zgoda na awarię, odrzucenie zapisu planu => plan niezapisany, tura kończy się bez ponowień."""
    llm = ScriptedLLM(call("record_event", kind="zone_failure", target_id="CH-02"),
                      call("compute_plan", horizon_h=12), draft_from, LLMReply(content="Gotowe."))
    agent, conn = _agent(monkeypatch, llm, answers=["zapisz", "odrzuc"])
    resp = asyncio.run(_turn(agent, POLECENIE_1))
    assert resp.stop_reason == "end_turn"
    assert [name for name, _ in engine] == ["record_event", "compute_plan"]      # save_plan nie doszedł do silnika
    assert len(conn.permissions) == 2
    tool_call, options = conn.permissions[0]
    assert [o.name for o in options] == ["Zapisz", "Odrzuć"] and [o.kind for o in options] == ["allow_once", "reject_once"]
    assert tool_call.title == "Zapis zdarzenia: potrzebna zgoda" and "CH-02" in tool_call.content[0].content.text
    starts = [u for u in conn.updates if u.session_update == "tool_call"]
    assert tool_call.tool_call_id == starts[0].tool_call_id                      # zgoda dotyczy tej karty narzędzia
    plan_req = conn.permissions[1][0]
    assert "Stan magazynu się nie zmienia" in plan_req.content[0].content.text
    last_end = [u for u in conn.updates if u.session_update == "tool_call_update"][-1]
    assert last_end.status == "failed" and "odrzucił" in last_end.content[0].content.text
    text = conn.updates[-1].content.text
    assert "Operator odrzucił zapis" in text and "zdarzenie E-001" in text and "PROJEKT" in text


def test_anulowana_prosba_to_odrzucenie(monkeypatch, engine):
    llm = ScriptedLLM(call("record_event", kind="zone_failure", target_id="CH-02"))
    agent, conn = _agent(monkeypatch, llm, answers=["cancelled"])
    asyncio.run(_turn(agent, "Zgłoś awarię chłodni CH-02."))
    assert engine == [] and "Niczego nie zmieniono" in conn.updates[-1].content.text


def test_brak_danych_bez_pytania_o_zgode(monkeypatch, engine):
    """Zgłoszenie bez terminu i tak nie zostanie zapisane: najpierw pytanie o termin, nie prośba o zgodę."""
    llm = ScriptedLLM(call("record_request", recipient_id="R-SZP", product_group="sucha", qty=80, unit="porcje"))
    agent, conn = _agent(monkeypatch, llm, answers=[])
    asyncio.run(_turn(agent, "Szpital zgłasza dodatkowe zapotrzebowanie na 80 porcji żywności suchej."))
    assert conn.permissions == [] and "termin" in conn.updates[-1].content.text.lower()


def test_cli_bez_pytania():
    assert Session().approve is None


def test_podglad_zmiany():
    from datetime import datetime
    p = change_preview("record_request", {"recipient_id": "R-SZP", "product_group": "sucha", "qty": 80, "unit": "porcje",
                                          "due": datetime(2026, 12, 5, 19, 0), "idempotency_key": "x"})
    assert p == "Zapis zgłoszenia: odbiorca: R-SZP, produkt albo grupa produktów: sucha, ilość: 80, jednostka: porcje, termin dostawy: 2026-12-05 19:00."
    assert "kursy: 1, braki: 1" in change_preview("save_plan", {"plan": sample_plan()})


def test_odpowiedzi_ide():
    assert permission.approved(s.RequestPermissionResponse(outcome=s.AllowedOutcome(outcome="selected", option_id="zapisz")))
    assert not permission.approved(s.RequestPermissionResponse(outcome=s.AllowedOutcome(outcome="selected", option_id="odrzuc")))
    assert not permission.approved(s.RequestPermissionResponse(outcome=s.DeniedOutcome(outcome="cancelled")))


@pytest.fixture
def demo_db(tmp_path, monkeypatch):
    db = tmp_path / "foodops.db"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "reset_demo.py")], check=True, capture_output=True,
                   env={**os.environ, "FOODOPS_DB": str(db)})
    monkeypatch.setenv("FOODOPS_DB", str(db))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    return db


def _count(db, table):
    with sqlite3.connect(db) as c:
        return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_odrzucenie_niczego_nie_zmienia_w_bazie(demo_db):
    """Kryterium T12 na prawdziwym silniku: odrzucony zapis = ta sama baza + wpis „zgoda” w dzienniku."""
    tables = ("events", "requests")
    before = {t: _count(demo_db, t) for t in tables}
    asked = []
    session = Session(approve=lambda name, args, preview: asked.append(preview) or False)
    out = execute("record_event", {"kind": "zone_failure", "target_id": "CH-02"}, session, "Zgłoś awarię chłodni CH-02.")
    assert not out.ok and out.rejected and session.saved == []
    assert {t: _count(demo_db, t) for t in tables} == before
    assert asked and "CH-02" in asked[0]
    with sqlite3.connect(demo_db) as c:
        row = c.execute("SELECT ok, summary FROM audit_log WHERE kind = 'zgoda' ORDER BY rowid DESC").fetchone()
    assert row[0] == 0 and "odrzucił" in row[1]
    session.approve = lambda *a: True
    assert execute("record_event", {"kind": "zone_failure", "target_id": "CH-02"}, session, "Zgłoś awarię chłodni CH-02.").ok
    assert _count(demo_db, "events") == before["events"] + 1
