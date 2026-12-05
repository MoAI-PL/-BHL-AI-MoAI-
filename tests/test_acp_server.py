"""T08: serwer ACP przez prawdziwe stdio (podproces), tak jak uruchamia go IDE."""
import asyncio
import os
import sys
from pathlib import Path

import acp
from acp import schema as s

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = os.name == "nt"
LAUNCHER = ROOT / "bin" / ("foodops-acp.cmd" if WINDOWS else "foodops-acp")


def _launch() -> tuple[str, list[str], dict]:
    """Jak IDE uruchamia agenta: na Windowsie plik .cmd przez cmd.exe, gdzie indziej skrypt sh. PATH bez naszego venv."""
    if WINDOWS:
        system = os.environ.get("SystemRoot", r"C:\Windows")
        cmd = os.path.join(system, "System32", "cmd.exe")
        return cmd, ["/c", str(LAUNCHER)], {"PATH": os.path.join(system, "System32"), "SystemRoot": system}
    return str(LAUNCHER), [], {"PATH": "/usr/bin:/bin"}


class RecordingClient(acp.Client):
    def __init__(self):
        self.updates = []

    async def session_update(self, session_id, update, **kw):
        self.updates.append(update)

    async def request_permission(self, options, session_id, tool_call, **kw):
        return s.RequestPermissionResponse(outcome=s.DeniedOutcome(outcome="cancelled"))


async def _conversation():
    client = RecordingClient()
    async with acp.spawn_agent_process(lambda agent: client, sys.executable, "-m", "foodops.acp_server",
                                       cwd=str(ROOT)) as (conn, proc):
        init = await asyncio.wait_for(conn.initialize(protocol_version=acp.PROTOCOL_VERSION), 5)
        sess = await conn.new_session(cwd=str(ROOT), mcp_servers=[])
        resp = await conn.prompt(session_id=sess.session_id,
                                 prompt=[s.TextContentBlock(type="text", text="Zgłoś awarię CH-02")])
    return init, sess, resp, client.updates


def test_rozmowa_acp_echo_i_narzedzie():
    init, sess, resp, updates = asyncio.run(_conversation())
    assert init.protocol_version == acp.PROTOCOL_VERSION and init.agent_info.title == "Offline FoodOps"
    assert sess.session_id.startswith("sesja-")
    assert resp.stop_reason == "end_turn"
    kinds = [u.session_update for u in updates]
    assert kinds == ["tool_call", "tool_call_update", "agent_message_chunk"]
    assert updates[0].title.startswith("Odczyt zapasów") and updates[1].status == "completed"
    assert "Zgłoś awarię CH-02" in updates[2].content.text


def test_stdout_tylko_dla_protokolu():
    """W kodzie serwera nie ma print(): stdout należy wyłącznie do JSON-RPC (6.4)."""
    import re
    src = (ROOT / "foodops" / "acp_server.py").read_text(encoding="utf-8")
    assert not re.search(r"^\s*print\(", src, re.M)


def test_start_przez_skrypt_z_innego_katalogu_bez_path(tmp_path):
    """IDE uruchamia bin/foodops-acp z obcego katalogu i bez naszego PATH."""
    async def run():
        client = RecordingClient()
        command, args, env = _launch()
        async with acp.spawn_agent_process(lambda agent: client, command, *args,
                                           cwd=str(tmp_path), env=env) as (conn, proc):
            init = await asyncio.wait_for(conn.initialize(protocol_version=acp.PROTOCOL_VERSION), 5)
            sess = await conn.new_session(cwd=str(tmp_path), mcp_servers=[])
            resp = await conn.prompt(session_id=sess.session_id, prompt=[s.TextContentBlock(type="text", text="hej")])
        return init, resp
    init, resp = asyncio.run(run())
    assert init.agent_info.title == "Offline FoodOps" and resp.stop_reason == "end_turn"


def test_instalacja_acp_json_dopisuje_i_robi_kopie(tmp_path, capsys):
    import json
    sys.path.insert(0, str(ROOT / "scripts"))
    import install_acp_config as inst
    cfg = tmp_path / "acp.json"
    cfg.write_text(json.dumps({"default_mcp_settings": {"use_idea_mcp": True},
                               "agent_servers": {"goose": {"command": "/x/goose", "args": ["acp"]}}}))
    assert inst.main(["--plik", str(cfg)]) == 0
    data = json.loads(cfg.read_text())
    assert data["agent_servers"]["goose"]["command"] == "/x/goose"          # cudzy agent nietknięty
    assert data["default_mcp_settings"] == {"use_idea_mcp": True}
    ours = data["agent_servers"]["Offline FoodOps"]
    assert Path(ours["command"]) == LAUNCHER and Path(ours["command"]).is_absolute()
    assert ours["use_idea_mcp"] is False and ours["use_custom_mcp"] is False
    assert list(tmp_path.glob("acp.json.bak-*"))
    assert inst.main(["--plik", str(cfg)]) == 0 and "Bez zmian" in capsys.readouterr().out
    bad = tmp_path / "zly.json"
    bad.write_text("{nie json")
    assert inst.main(["--plik", str(bad)]) == 1 and bad.read_text() == "{nie json"


def test_anulowanie_konczy_ture_cancelled():
    """session/cancel w trakcie narzędzia: tura kończy się stopReason cancelled, bez odpowiedzi końcowej."""
    async def run():
        client = RecordingClient()
        async with acp.spawn_agent_process(lambda agent: client, sys.executable, "-m", "foodops.acp_server",
                                           cwd=str(ROOT)) as (conn, proc):
            await conn.initialize(protocol_version=acp.PROTOCOL_VERSION)
            sess = await conn.new_session(cwd=str(ROOT), mcp_servers=[])
            turn = asyncio.create_task(conn.prompt(session_id=sess.session_id,
                                                   prompt=[s.TextContentBlock(type="text", text="plan")]))
            await asyncio.sleep(0.05)
            await conn.cancel(session_id=sess.session_id)
            return await asyncio.wait_for(turn, 5), client.updates
    resp, updates = asyncio.run(run())
    assert resp.stop_reason == "cancelled"
    assert "agent_message_chunk" not in [u.session_update for u in updates]


def test_nieznana_sesja_to_blad_protokolu():
    async def run():
        client = RecordingClient()
        async with acp.spawn_agent_process(lambda agent: client, sys.executable, "-m", "foodops.acp_server",
                                           cwd=str(ROOT)) as (conn, proc):
            init = await conn.initialize(protocol_version=acp.PROTOCOL_VERSION)
            try:
                await conn.prompt(session_id="sesja-obca", prompt=[s.TextContentBlock(type="text", text="x")])
            except acp.RequestError as e:
                return init, e
        return init, None
    init, err = asyncio.run(run())
    assert err is not None and err.code == -32602
    caps = init.agent_capabilities
    assert caps.load_session is False and caps.prompt_capabilities.image is False and init.auth_methods == []


def test_zmieniona_nazwa_agenta_wraca_do_stalej(tmp_path, capsys):
    """Ktoś zmienił klucz w acp.json: instalator przywraca „Offline FoodOps” i nie zostawia duplikatu."""
    import json
    sys.path.insert(0, str(ROOT / "scripts"))
    import install_acp_config as inst
    cfg = tmp_path / "acp.json"
    cfg.write_text(json.dumps({"agent_servers": {
        "FoodOps demo": {"command": str(ROOT / "bin" / "foodops-acp"), "args": []},
        "goose": {"command": "/x/goose", "args": ["acp"]}}}))
    assert inst.main(["--plik", str(cfg)]) == 0
    servers = json.loads(cfg.read_text())["agent_servers"]
    assert set(servers) == {"Offline FoodOps", "goose"}
    assert "AIR-7202" in capsys.readouterr().err


def test_nazwa_agenta_jest_jedna_w_kodzie_i_przykladzie():
    import json
    sys.path.insert(0, str(ROOT / "scripts"))
    import install_acp_config as inst
    from foodops import acp_server
    example = json.loads((ROOT / "acp" / "acp.json.example").read_text(encoding="utf-8"))
    assert inst.AGENT == acp_server.AGENT_NAME == "Offline FoodOps"
    assert list(example["agent_servers"]) == ["Offline FoodOps"]
