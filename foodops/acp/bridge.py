"""T10: most ACP ↔ pętla agenta (MASTER_PROMPT.md 6.4).

Pętla agenta (foodops/agent/loop.py) jest synchroniczna i zgłasza zdarzenia `tool_start` / `tool_end`.
Tu zamieniamy je na aktualizacje ACP:
- `tool_call`: polski tytuł, rodzaj (read / search / edit / think), argumenty (`rawInput`);
- `tool_call_update`: status, krótki wynik po polsku i `locations` (bezwzględna ścieżka + linia)
  do pliku procedury albo raportu planu, które IDE otwiera kliknięciem;
- `plan`: lista kroków pracy agenta (każde narzędzie to krok);
- odpowiedź końcowa (format 4.2 z kodu, nie z modelu) jako `agent_message_chunk`.
Nic tu nie pisze na stdout.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from acp import schema as s

from foodops.agent.tools import FIELD_PL, KINDS, TITLES, ToolOutcome

ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = ROOT / "reports"
SHORT = 300  # krótki wynik w karcie narzędzia; pełna odpowiedź idzie w tekście


class Cancelled(Exception):
    """Operator anulował turę (session/cancel). Przerywa pętlę przed kolejnym narzędziem."""


def _value(x: Any) -> Any:
    return getattr(x, "value", x)


def _cite(hit: Any) -> str:
    return f"{hit.procedure_id} v{hit.version} {hit.section} ({Path(hit.path).name}:{hit.line})"


def summary(out: ToolOutcome) -> str:
    """Krótki wynik narzędzia po polsku (karta narzędzia w IDE). Liczby wyłącznie z wyniku silnika."""
    if out.missing_fields:
        return "Brakuje danych: " + ", ".join(FIELD_PL.get(f, f) for f in out.missing_fields) + "."
    if not out.ok:
        return (out.error or "Błąd narzędzia.")[:SHORT]
    r = out.result
    if out.name == "search_procedures":
        hits = list(r or [])
        if not hits:
            return "Brak pasującego fragmentu procedury."
        return "Znaleziono: " + "; ".join(_cite(h) for h in hits[:3])
    if out.name in ("record_event", "record_request") and r is not None:
        rid = getattr(r, "record_id", None) or "—"
        if getattr(r, "duplicate", False):
            return f"Już zapisane wcześniej ({rid}), nic nie zdublowano."
        return f"Zapisano {rid}." if getattr(r, "saved", False) else "Nie zapisano."
    if out.name in ("compute_plan", "get_plan", "save_plan") and r is not None:
        ver = getattr(r, "version", None)
        head = f"Plan v{ver}" if ver else "Projekt planu (niezapisany)"
        parts = [f"kursy: {len(getattr(r, 'trips', []) or [])}",
                 f"braki: {len(getattr(r, 'shortages', []) or [])}",
                 f"wstrzymane partie: {len(getattr(r, 'holds', []) or [])}"]
        if getattr(r, "violations", None):
            parts.append(f"naruszenia: {len(r.violations)}")
        return f"{head}: " + ", ".join(parts) + "."
    if out.name == "diff_plans" and r is not None:
        changes = getattr(r, "changes", None)
        return f"Zmian między wersjami: {len(changes)}." if changes is not None else "Porównanie gotowe."
    if out.name == "get_inventory" and r is not None:
        lots = getattr(r, "lots", None)
        return f"Partie w eksporcie: {len(lots)}." if lots is not None else "Stan odczytany."
    return "Gotowe."


def locations(out: ToolOutcome) -> list[s.ToolCallLocation]:
    """Pliki do otwarcia kliknięciem: fragmenty procedur oraz raport zapisanej wersji planu (T23), jeśli istnieje."""
    locs = [s.ToolCallLocation(path=str(Path(l["path"]).resolve()), line=int(l["line"])) for l in out.locations]
    ver = getattr(out.result, "version", None) if out.ok else None
    if ver:
        report = REPORTS_DIR / f"plan_v{ver}.md"
        if report.exists():
            locs.append(s.ToolCallLocation(path=str(report.resolve()), line=1))
    return locs


def tool_start(call_id: str, name: str, args: dict) -> s.ToolCallStart:
    return s.ToolCallStart(session_update="tool_call", tool_call_id=call_id, title=TITLES.get(name, name),
                           kind=KINDS.get(name, "other"), status="in_progress", raw_input=_jsonable(args))


def tool_end(call_id: str, out: ToolOutcome) -> s.ToolCallProgress:
    return s.ToolCallProgress(
        session_update="tool_call_update", tool_call_id=call_id, status="completed" if out.ok else "failed",
        content=[s.ContentToolCallContent(type="content", content=s.TextContentBlock(type="text", text=summary(out)))],
        locations=locations(out) or None)


def plan_update(steps: list[dict]) -> s.AgentPlanUpdate:
    return s.AgentPlanUpdate(session_update="plan", entries=[
        s.PlanEntry(content=st["content"], priority="medium", status=st["status"]) for st in steps])


def for_ide(text: str) -> str:
    """Air pokazuje odpowiedź jako Markdown: pojedynczy znak nowej linii znika, a wcięcia też.
    Zachowujemy układ formatu 4.2: twarde łamanie linii i wcięcia jako spacje niełamiące."""
    lines = []
    for line in text.splitlines():
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        lines.append("\u00a0" * indent + stripped)
    return "  \n".join(lines)


def message(text: str) -> s.AgentMessageChunk:
    return s.AgentMessageChunk(session_update="agent_message_chunk",
                               content=s.TextContentBlock(type="text", text=for_ide(text)))


def interrupted_text(saved: list[str], cancelled: bool, error: Optional[str] = None) -> str:
    """Stan wykonania po przerwaniu: co zostało zapisane (MASTER_PROMPT 6.4, 9.3)."""
    head = "Przerwano na prośbę operatora." if cancelled else "Wystąpił błąd po stronie agenta (szczegóły w var/log/acp.log)."
    done = ("Zapisane w tej turze: " + ", ".join(saved) + ".") if saved else "W tej turze nic nie zapisano."
    return f"{head} {done}"


def _jsonable(x: Any) -> Any:
    x = _value(x)
    if isinstance(x, dict):
        return {k: _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if x is None or isinstance(x, (str, int, float, bool)):
        return x
    return str(x)
