"""T12: zgoda operatora w Air przed zapisem (MASTER_PROMPT.md 6.4: session/request_permission).

Przed zapisem zdarzenia, zgłoszenia i wersji planu agent pyta IDE: „Zapisz” / „Odrzuć”, z podglądem zmiany.
Odrzucenie = brak zmiany + wpis w dzienniku (robi to foodops/agent/tools.py). Anulowanie tury w czasie
pytania (Air odpowiada wtedy „cancelled”) też traktujemy jak odrzucenie.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable

from acp import schema as s

from foodops.agent.tools import TITLES

log = logging.getLogger("foodops.acp")

SAVE, REJECT = "zapisz", "odrzuc"
OPTIONS = [
    s.PermissionOption(option_id=SAVE, name="Zapisz", kind="allow_once"),
    s.PermissionOption(option_id=REJECT, name="Odrzuć", kind="reject_once"),
]
WAIT_S = 15 * 60  # operator pod presją może odejść od laptopa; po tym czasie traktujemy jak „Odrzuć”


def request(call_id: str, name: str, preview: str) -> s.ToolCallUpdate:
    return s.ToolCallUpdate(
        tool_call_id=call_id, title=f"{TITLES.get(name, name)}: potrzebna zgoda", kind="edit", status="pending",
        content=[s.ContentToolCallContent(type="content", content=s.TextContentBlock(type="text", text=preview))])


def approved(response: Any) -> bool:
    outcome = getattr(response, "outcome", None)
    return getattr(outcome, "outcome", None) == "selected" and getattr(outcome, "option_id", None) == SAVE


def make_approver(conn: Any, session_id: str, loop: asyncio.AbstractEventLoop,
                  current_call: Callable[[], str]) -> Callable[[str, dict, str], bool]:
    """Funkcja dla Session.approve. Wołana z wątku pętli agenta; czeka na odpowiedź IDE."""

    def approve(name: str, args: dict, preview: str) -> bool:
        future = asyncio.run_coroutine_threadsafe(conn.request_permission(
            session_id=session_id, tool_call=request(current_call(), name, preview), options=OPTIONS), loop)
        try:
            ok = approved(future.result(WAIT_S))
        except Exception as e:  # brak odpowiedzi albo błąd protokołu: bezpiecznie = nie zapisujemy
            log.warning("zgoda %s: brak odpowiedzi IDE (%s), traktuję jak odrzucenie", name, e)
            future.cancel()
            return False
        log.info("zgoda %s: %s", name, "zapisz" if ok else "odrzuć")
        return ok

    return approve
