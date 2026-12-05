"""Serwer ACP Offline FoodOps (MASTER_PROMPT.md 6.4). T08: protokół i start; T10: pętla agenta (foodops/acp/bridge.py).

IDE (JetBrains, AI Chat / Air) uruchamia ten proces i rozmawia z nim JSON-RPC przez stdin/stdout.
ZASADA: stdout należy wyłącznie do protokołu. Żadnego print(); logi na stderr i do var/log/acp.log.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import uuid
from pathlib import Path
from typing import Any

import acp
from acp import schema as s

from foodops.acp import bridge, permission
from foodops.agent import loop as agent_loop
from foodops.agent.tools import Session

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "var" / "log" / "acp.log"
AGENT_NAME = "Offline FoodOps"
VERSION = "0.2.0"

log = logging.getLogger("foodops.acp")


def setup_logging() -> None:
    """Logi na stderr i do pliku. Nigdy na stdout (zepsułoby protokół)."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for h in (logging.StreamHandler(sys.stderr), logging.FileHandler(LOG_FILE, encoding="utf-8")):
        h.setFormatter(fmt)
        root.addHandler(h)


def _text(block: Any) -> str:
    """Tekst z bloku treści polecenia (inne typy bloków pomijamy)."""
    if isinstance(block, dict):
        return block.get("text", "") if block.get("type") == "text" else ""
    return getattr(block, "text", "") or ""


class FoodOpsAgent(acp.Agent):
    def __init__(self) -> None:
        self.conn: Any = None
        self.sessions: dict[str, dict] = {}
        self.cancelled: set[str] = set()

    def on_connect(self, conn: Any) -> None:
        self.conn = conn

    # -------------------------------------------------- 1. powitanie (szybko, bez ładowania modelu)
    async def initialize(self, protocol_version: int, client_capabilities: Any = None, client_info: Any = None,
                         **kwargs: Any) -> s.InitializeResponse:
        log.info("initialize: protokół klienta %s, klient %s", protocol_version, getattr(client_info, "name", "?"))
        return s.InitializeResponse(
            protocol_version=acp.PROTOCOL_VERSION,
            # Uczciwie: tylko tekst (obrazy/pliki z IDE pomijamy), bez wznawiania sesji, bez logowania.
            agent_capabilities=s.AgentCapabilities(
                load_session=False,
                prompt_capabilities=s.PromptCapabilities(image=False, audio=False, embedded_context=False)),
            auth_methods=[],
            agent_info=s.Implementation(name="foodops", title=AGENT_NAME, version=VERSION),
        )

    async def authenticate(self, method_id: str, **kwargs: Any) -> None:
        return None  # działa lokalnie, bez logowania

    # -------------------------------------------------- 2. nowa rozmowa
    async def new_session(self, cwd: str, mcp_servers: Any = None, **kwargs: Any) -> s.NewSessionResponse:
        sid = f"sesja-{uuid.uuid4().hex[:8]}"
        self.sessions[sid] = {"cwd": cwd}
        log.info("new_session %s (cwd=%s)", sid, cwd)
        return s.NewSessionResponse(session_id=sid)

    # -------------------------------------------------- 3. polecenie operatora
    async def prompt(self, session_id: str, prompt: list[Any], **kwargs: Any) -> s.PromptResponse:
        if session_id not in self.sessions:
            # Spec ACP: polecenie tylko w sesji utworzonej przez session/new (błąd JSON-RPC -32602).
            raise acp.RequestError.invalid_params({"sessionId": session_id, "powod": "nieznana sesja"})
        self.cancelled.discard(session_id)
        text = " ".join(t for t in (_text(b) for b in prompt) if t).strip()
        log.info("prompt %s: %r", session_id, text[:200])
        try:
            await self._handle_prompt(session_id, text)
        except Exception:  # każda tura kończy się end_turn, także przy błędzie (6.4)
            log.exception("błąd w obsłudze polecenia")
            await self._say(session_id, "Wystąpił błąd po stronie agenta. Szczegóły w var/log/acp.log.")
        reason = "cancelled" if session_id in self.cancelled else "end_turn"
        return s.PromptResponse(stop_reason=reason)

    async def cancel(self, session_id: str, **kwargs: Any) -> None:
        log.info("cancel %s", session_id)
        self.cancelled.add(session_id)

    # -------------------------------------------------- T10: pętla agenta
    async def _handle_prompt(self, session_id: str, text: str) -> None:
        """Pętla agenta (synchroniczna) w osobnym wątku; jej zdarzenia przekazujemy do IDE w kolejności."""
        session = self.sessions[session_id].setdefault("agent", Session())
        if not text:
            await self._say(session_id, "Puste polecenie. Napisz, co mam zrobić, np. „Pokaż stan magazynu”.")
            return
        aloop = asyncio.get_running_loop()
        turn = uuid.uuid4().hex[:6]
        steps: list[dict] = []
        current = {"id": ""}
        saved_before = len(session.saved)
        # T12: przed każdym zapisem prośba o zgodę w IDE („Zapisz” / „Odrzuć”), z podglądem zmiany.
        session.approve = permission.make_approver(self.conn, session_id, aloop, lambda: current["id"])

        def send(update: Any) -> None:
            asyncio.run_coroutine_threadsafe(self._update(session_id, update), aloop).result(30)

        def on_event(kind: str, data: dict) -> None:
            call_id = f"{turn}-{data['id']}"
            if kind == "tool_start":
                if session_id in self.cancelled:
                    raise bridge.Cancelled()  # nie zaczynamy kolejnego narzędzia po anulowaniu
                current["id"] = call_id
                steps.append({"id": call_id, "content": bridge.TITLES.get(data["name"], data["name"]),
                              "status": "in_progress"})
                send(bridge.plan_update(steps))
                send(bridge.tool_start(call_id, data["name"], data.get("args") or {}))
            elif kind == "tool_end":
                send(bridge.tool_end(call_id, data["outcome"]))
                for st in steps:
                    if st["id"] == call_id:
                        st["status"] = "completed"
                send(bridge.plan_update(steps))

        try:
            result = await asyncio.to_thread(agent_loop.run, text, session, None, on_event)
        except bridge.Cancelled:
            await self._say(session_id, bridge.interrupted_text(session.saved[saved_before:], cancelled=True))
            return
        except Exception:
            log.exception("błąd pętli agenta")
            await self._say(session_id, bridge.interrupted_text(session.saved[saved_before:], cancelled=False))
            return
        if session_id in self.cancelled:
            await self._say(session_id, bridge.interrupted_text(result.saved, cancelled=True))
            return
        await self._say(session_id, result.text)

    async def _say(self, session_id: str, text: str) -> None:
        await self._update(session_id, bridge.message(text))

    async def _update(self, session_id: str, update: Any) -> None:
        await self.conn.session_update(session_id=session_id, update=update)


def main() -> None:
    setup_logging()
    log.info("start %s %s (ACP %s)", AGENT_NAME, VERSION, acp.PROTOCOL_VERSION)
    asyncio.run(acp.run_agent(FoodOpsAgent()))


if __name__ == "__main__":
    main()
