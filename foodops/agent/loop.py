"""Pętla agenta (MASTER_PROMPT.md 9.3). T19.

polecenie -> model wybiera narzędzie -> walidacja -> silnik -> wynik do modelu -> ... -> krótka odpowiedź.
Model tylko wybiera narzędzia. Liczby i plan pokazuje kod (render.py).
Limit kroków, jedna poprawka błędnych argumentów, brak danych => pytanie zamiast zgadywania,
a przy awarii modelu czytelny stan wykonania zamiast wyjątku.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Callable, Optional

from foodops.agent import render
from foodops.agent.prompts import SYSTEM_PROMPT
from foodops.agent.tools import MUTATING, Session, ToolOutcome, execute, missing_question
from foodops.agent.tools_spec import ollama_tools
from foodops.domain import models as m
from foodops.llm.client import LLM, LLMUnavailable, OllamaLLM

log = logging.getLogger(__name__)

# on_event(rodzaj, dane): "tool_start" / "tool_end" (dla ACP: tool_call / tool_call_update, T10)
EventCallback = Callable[[str, dict], None]

CLI_HINT = "Bez modelu ten sam plan dają komendy: python -m foodops.cli plan (oraz awaria, zgloszenie, roznice)."


@dataclass
class AgentResult:
    text: str                                   # pełna odpowiedź dla operatora (wstęp + plan 4.2)
    intro: str = ""                             # zdania modelu (sprawdza je strażnik liczb, T20)
    outcomes: list[ToolOutcome] = field(default_factory=list)
    saved: list[str] = field(default_factory=list)  # zmiany zapisane w tej turze
    plan: Optional[m.PlanVersion] = None
    diff: Optional[m.PlanDiff] = None
    stop_reason: str = "end_turn"               # end_turn | missing_fields | max_steps | llm_error | bad_args
    error: str = ""


def _max_steps() -> int:
    try:
        return int(os.environ.get("FOODOPS_MAX_STEPS", "6"))
    except ValueError:
        return 6


def _assistant_msg(content: str, calls) -> dict:
    return {"role": "assistant", "content": content,
            "tool_calls": [{"function": {"name": c.name, "arguments": c.arguments}} for c in calls]}


def run(prompt: str, session: Optional[Session] = None, llm: Optional[LLM] = None,
        on_event: Optional[EventCallback] = None, max_steps: Optional[int] = None) -> AgentResult:
    session = session or Session()
    llm = llm or OllamaLLM()
    max_steps = max_steps or _max_steps()
    emit = on_event or (lambda kind, data: None)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *session.history, {"role": "user", "content": prompt}]
    tools = ollama_tools()
    outcomes: list[ToolOutcome] = []
    saved_before = len(session.saved)
    plan_before, diff_before = session.last_plan, session.last_diff
    steps = corrections = 0
    intro, stop, error = "", "end_turn", ""

    while True:
        try:
            reply = llm.chat(messages, tools)
        except LLMUnavailable as e:
            stop, error = "llm_error", str(e)
            break
        if not reply.tool_calls:
            intro = _strip_thinking(reply.content)
            break
        messages.append(_assistant_msg(reply.content, reply.tool_calls))
        for call in reply.tool_calls:
            if steps >= max_steps:
                stop = "max_steps"
                break
            steps += 1
            call_id = f"call-{len(outcomes) + 1}"
            emit("tool_start", {"id": call_id, "name": call.name, "args": call.arguments})
            out = execute(call.name, call.arguments, session, prompt)
            outcomes.append(out)
            emit("tool_end", {"id": call_id, "outcome": out})
            log.info("narzędzie %s ok=%s %s", call.name, out.ok, out.error)
            messages.append({"role": "tool", "tool_name": call.name, "content": out.model_text or out.error})
            if out.validation_error:
                corrections += 1
                if corrections > 1:
                    stop, error = "bad_args", out.error
                    break
            if out.missing_fields:
                stop = "missing_fields"
                intro = missing_question(out.missing_fields)
                break
        if stop != "end_turn":
            break

    # Projekt policzony, ale model zapomniał go zapisać: zapisujemy sami (8.6: zapis = nowa wersja,
    # bez zmiany stanu magazynu), bo porównanie wersji wymaga zapisanych wersji. Zgodę operatora dokłada T12.
    draft = session.last_plan
    if (stop == "end_turn" and draft is not None and draft is not plan_before and draft.version is None
            and draft.draft_id and not draft.violations):
        call_id = f"call-{len(outcomes) + 1}"
        emit("tool_start", {"id": call_id, "name": "save_plan", "args": {"draft_id": draft.draft_id}})
        out = execute("save_plan", {"draft_id": draft.draft_id}, session, prompt)
        outcomes.append(out)
        emit("tool_end", {"id": call_id, "outcome": out})

    saved = session.saved[saved_before:]
    plan = session.last_plan if session.last_plan is not plan_before else None
    diff = session.last_diff if session.last_diff is not diff_before else None

    parts: list[str] = []
    if stop == "llm_error":
        parts.append(error)
        parts.append(_state(saved, plan))
        parts.append(CLI_HINT)
    elif stop == "bad_args":
        parts.append("Nie udało się poprawnie wywołać narzędzia: " + error)
        parts.append(_state(saved, plan))
    elif stop == "max_steps":
        parts.append(f"Przerwałem po {max_steps} krokach, żeby nie działać bez końca.")
        parts.append(_state(saved, plan))
    elif intro:
        parts.append(intro)
    if stop == "end_turn" and any(o.name in MUTATING for o in outcomes):
        # Fakt z kodu, nie z modelu: model nie może „ogłosić” zapisu, którego nie było.
        parts.append(("Zapisano w tej turze: " + ", ".join(saved) + ".") if saved else "W tej turze nic nie zapisano.")
    failed = [o for o in outcomes if not o.ok and not o.validation_error]
    if failed and stop == "end_turn":
        parts.append("Nie wykonano: " + "; ".join(o.error for o in failed))
    if plan is not None:
        parts.append(render.render_plan(plan, diff=diff, ctx=render.context_from_engine()))
    elif diff is not None:
        parts.append(render.render_diff(diff))

    text = "\n\n".join(p for p in parts if p).strip()
    session.history += [{"role": "user", "content": prompt}, {"role": "assistant", "content": intro or text[:500]}]
    return AgentResult(text=text, intro=intro, outcomes=outcomes, saved=saved, plan=plan, diff=diff,
                       stop_reason=stop, error=error)


def _strip_thinking(text: str) -> str:
    """Modele „thinking” potrafią zostawić rozumowanie w treści; operator widzi tylko odpowiedź."""
    if "</think>" in text:
        text = text.split("</think>")[-1]
    return text.strip()


def _state(saved: list[str], plan: Optional[m.PlanVersion]) -> str:
    """Stan wykonania po przerwaniu (9.3): co zapisano, a czego nie."""
    done = ("Zapisano: " + ", ".join(saved) + ".") if saved else "Nic nie zapisano."
    if plan is None:
        done += " Plan nie został przeliczony."
    elif plan.version is None:
        done += " Projekt planu przeliczony, ale nie zapisany."
    return done
