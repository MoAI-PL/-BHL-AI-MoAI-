"""T10: serwer ACP z pętlą agenta, w procesie, z atrapą modelu i podstawionym silnikiem (bez Ollamy)."""
import asyncio
import threading

from acp import schema as s

from foodops import acp_server
from foodops.acp import bridge
from foodops.agent import loop as agent_loop
from foodops.agent import render
from foodops.agent.tools import ToolOutcome
from foodops.domain import models as m
from foodops.llm.client import LLMReply, LLMUnavailable
from test_petla_agenta import POLECENIE_1, ScriptedLLM, call, draft_from, engine, sample_plan  # noqa: F401


class FakeConn:
    """Atrapa IDE: zapisuje aktualizacje i odpowiada na prośby o zgodę (T12) z listy `answers`."""

    def __init__(self, answers=("zapisz",) * 10):
        self.updates = []
        self.permissions = []
        self.answers = list(answers)

    async def session_update(self, session_id, update, **kw):
        self.updates.append(update)

    async def request_permission(self, session_id, tool_call, options, **kw):
        self.permissions.append((tool_call, options))
        answer = self.answers.pop(0)
        if answer == "cancelled":
            return s.RequestPermissionResponse(outcome=s.DeniedOutcome(outcome="cancelled"))
        return s.RequestPermissionResponse(outcome=s.AllowedOutcome(outcome="selected", option_id=answer))


def _agent(monkeypatch, llm, answers=("zapisz",) * 10):
    monkeypatch.setattr(agent_loop, "OllamaLLM", lambda: llm)
    agent = acp_server.FoodOpsAgent()
    conn = FakeConn(answers)
    agent.on_connect(conn)
    return agent, conn


async def _turn(agent, text, cancel_after=None):
    sess = await agent.new_session(cwd=".", mcp_servers=[])
    task = asyncio.create_task(agent.prompt(sess.session_id, [s.TextContentBlock(type="text", text=text)]))
    if cancel_after is not None:
        await cancel_after.wait_async()
        await agent.cancel(sess.session_id)
    return await task


def _kinds(conn):
    return [u.session_update for u in conn.updates]


def test_polecenie_1_narzedzia_plan_krokow_i_odpowiedz_4_2(monkeypatch, engine):
    llm = ScriptedLLM(call("record_event", kind="zone_failure", target_id="CH-02"),
                      call("compute_plan", horizon_h=12), draft_from,
                      LLMReply(content="Zapisałem awarię CH-02 i przygotowałem plan."))
    agent, conn = _agent(monkeypatch, llm)
    resp = asyncio.run(_turn(agent, POLECENIE_1))
    assert resp.stop_reason == "end_turn"
    starts = [u for u in conn.updates if u.session_update == "tool_call"]
    ends = [u for u in conn.updates if u.session_update == "tool_call_update"]
    assert [u.title for u in starts] == ["Zapis zdarzenia", "Obliczenie planu", "Zapis wersji planu"]
    assert [u.kind for u in starts] == ["edit", "think", "edit"]
    assert starts[0].raw_input["target_id"] == "CH-02"
    assert [u.tool_call_id for u in starts] == [u.tool_call_id for u in ends] and all(u.status == "completed" for u in ends)
    assert ends[0].content[0].content.text == "Zapisano E-001."
    assert "kursy: 1" in ends[1].content[0].content.text and "braki: 1" in ends[1].content[0].content.text
    plans = [u for u in conn.updates if u.session_update == "plan"]
    assert [e.status for e in plans[-1].entries] == ["completed"] * 3
    assert [e.content for e in plans[-1].entries] == [u.title for u in starts]
    final = conn.updates[-1]
    assert final.session_update == "agent_message_chunk"
    text = final.content.text
    plan_text = render.render_plan(sample_plan(version=2), ctx=render.RenderContext())
    assert "KURSY" in text and plan_text.splitlines()[0].split(" · ")[0] in text   # format 4.2 z kodu


def test_brak_terminu_pytanie_i_karta_z_brakujacym_polem(monkeypatch, engine):
    llm = ScriptedLLM(call("record_request", recipient_id="R-SZP", product_group="sucha", qty=80, unit="porcje"))
    agent, conn = _agent(monkeypatch, llm)
    resp = asyncio.run(_turn(agent, "Szpital zgłasza dodatkowe zapotrzebowanie na 80 porcji żywności suchej."))
    assert resp.stop_reason == "end_turn"
    end = next(u for u in conn.updates if u.session_update == "tool_call_update")
    assert "termin dostawy" in end.content[0].content.text
    assert "termin" in conn.updates[-1].content.text.lower()


def test_model_wylaczony_czytelny_komunikat(monkeypatch, engine):
    agent, conn = _agent(monkeypatch, ScriptedLLM(LLMUnavailable("Model nie odpowiada.")))
    resp = asyncio.run(_turn(agent, "Przygotuj plan wydań na 12 godzin."))
    assert resp.stop_reason == "end_turn"
    assert "Model nie odpowiada." in conn.updates[-1].content.text


def test_anulowanie_przed_kolejnym_narzedziem(monkeypatch, engine):
    """session/cancel w trakcie myślenia modelu: następne narzędzie się nie zaczyna, nic nie zapisano."""
    thinking, release = threading.Event(), threading.Event()

    def slow(messages):
        thinking.set()
        release.wait(5)
        return call("record_event", kind="zone_failure", target_id="CH-02")

    agent, conn = _agent(monkeypatch, ScriptedLLM(slow))

    async def run():
        sess = await agent.new_session(cwd=".", mcp_servers=[])
        task = asyncio.create_task(agent.prompt(sess.session_id, [s.TextContentBlock(type="text", text=POLECENIE_1)]))
        await asyncio.to_thread(thinking.wait, 5)
        await agent.cancel(sess.session_id)
        release.set()
        return await task
    resp = asyncio.run(run())
    assert resp.stop_reason == "cancelled"
    assert "tool_call" not in _kinds(conn) and not engine
    assert "Przerwano" in conn.updates[-1].content.text and "nic nie zapisano" in conn.updates[-1].content.text


def test_blad_petli_stan_wykonania(monkeypatch):
    agent, conn = _agent(monkeypatch, None)

    def boom(*a, **kw):
        raise RuntimeError("awaria")
    monkeypatch.setattr(agent_loop, "run", boom)
    resp = asyncio.run(_turn(agent, "Pokaż stan"))
    assert resp.stop_reason == "end_turn"
    assert "nic nie zapisano" in conn.updates[-1].content.text and "acp.log" in conn.updates[-1].content.text


def test_puste_polecenie(monkeypatch):
    agent, conn = _agent(monkeypatch, None)
    assert asyncio.run(_turn(agent, "  ")).stop_reason == "end_turn"
    assert _kinds(conn) == ["agent_message_chunk"]


def test_podsumowania_i_lokalizacje(tmp_path, monkeypatch):
    hit = m.ProcedureHit(procedure_id="PRC-CH-001", version="1.2", section="§3.1", text="Wstrzymaj partie.",
                         path=str(tmp_path / "PRC-CH-001.md"), line=12)
    out = ToolOutcome(name="search_procedures", args={"query": "x"}, ok=True, result=[hit],
                      locations=[{"path": hit.path, "line": 12}])
    assert bridge.summary(out) == "Znaleziono: PRC-CH-001 v1.2 §3.1 (PRC-CH-001.md:12)"
    assert [(l.path, l.line) for l in bridge.locations(out)] == [(str((tmp_path / "PRC-CH-001.md").resolve()), 12)]
    bad = ToolOutcome(name="compute_plan", args={}, ok=False, error="Silnik nie działa.")
    assert bridge.summary(bad) == "Silnik nie działa." and bridge.tool_end("c1", bad).status == "failed"
    dup = ToolOutcome(name="record_request", args={}, ok=True, result=m.RecordResult(saved=True, record_id="Z-9", duplicate=True))
    assert "nic nie zdublowano" in bridge.summary(dup)
    monkeypatch.setattr(bridge, "REPORTS_DIR", tmp_path)
    (tmp_path / "plan_v3.md").write_text("# plan", encoding="utf-8")
    saved = ToolOutcome(name="save_plan", args={}, ok=True, result=sample_plan(version=3))
    assert [l.path for l in bridge.locations(saved)] == [str((tmp_path / "plan_v3.md").resolve())]


def test_uklad_4_2_w_markdown_air():
    text = bridge.for_ide("PLAN v1\n\nKURSY\n  K1  V1\n      → Szpital")
    assert text == "PLAN v1  \n  \nKURSY  \n\u00a0\u00a0K1  V1  \n\u00a0\u00a0\u00a0\u00a0\u00a0\u00a0→ Szpital"
