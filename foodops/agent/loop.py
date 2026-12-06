"""Pętla agenta (MASTER_PROMPT.md 9.3). T19.

polecenie -> model wybiera narzędzie -> walidacja -> silnik -> wynik do modelu -> ... -> krótka odpowiedź.
Model tylko wybiera narzędzia. Liczby i plan pokazuje kod (render.py).
Limit kroków, jedna poprawka błędnych argumentów, brak danych => pytanie zamiast zgadywania,
a przy awarii modelu czytelny stan wykonania zamiast wyjątku.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from foodops import audit
from foodops.agent import chat_view, guard, render, summary
from foodops.agent.prompts import SYSTEM_PROMPT
from foodops.agent.tools import MUTATING, Session, ToolOutcome, execute, missing_question
from foodops.agent.tools_spec import TOOLS_BY_NAME, ollama_tools

TOOL_NAMES = set(TOOLS_BY_NAME)
from foodops.domain import models as m
from foodops.llm.client import LLM, LLMUnavailable, OllamaLLM, _env, parse_text_tool_calls

log = logging.getLogger(__name__)

# on_event(rodzaj, dane): "tool_start" / "tool_end" (dla ACP: tool_call / tool_call_update, T10)
EventCallback = Callable[[str, dict], None]

# Odmowy i pytania o procedury rozstrzyga kod przed modelem: foodops/agent/guard.py (T20, warstwa A).
REFUSAL = guard.REFUSE_RELEASE

# Polecenia, które wymagają narzędzia, i zdania, którymi model „ogłasza” wykonanie.
ACTION_RE = re.compile(r"zapisz|zgło[sś]|zgłasza|przelicz|oblicz|przygotuj plan|plan wyda|awari|pokaż (stan|parti|plan)|"
                       r"ile (mamy|jest)|termin dostawy|porówna|zmieni")
CLAIM_RE = re.compile(r"zapisa[nł]|zarejestrowa|obliczon|przeliczon|zapisuj|obliczam|zostanie zapisan|wersj[ai] \d")
# Wyraźne polecenie przeliczenia planu (nie samo słowo „plan”: „pokaż plan” to odczyt zapisanej wersji).
PLAN_RE = re.compile(r"przelicz|przygotuj\s+(nowy\s+)?plan|oblicz\s+(nowy\s+)?plan|plan\s+wyda|policz\s+(jeszcze\s+raz|plan|od\s+nowa)")
NUDGE = ("Nie wywołałeś żadnego narzędzia. Nie opisuj wyników i nie podawaj liczb z pamięci: wywołaj właściwe "
         "narzędzie (record_event, record_request, compute_plan, get_inventory…) albo zapytaj o brakujące dane.")

# Operator rezygnuje z dopowiedzenia („nieważne”, „anuluj”) albo zmienia temat: oczekujące pytanie przepada.
CANCEL_RE = re.compile(r"^\W*(anuluj|niewazne|nie\s+wazne|zapomnij|pomin|rezygnuj|odwolaj|stop|nie\s+zapisuj|jednak\s+nie)\b")
MAX_EVENTS = 12  # zapisy zdarzeń z jednego raportu („padły CH-01, CH-02, V1…”) liczymy osobno od innych kroków

DIFF_RE = re.compile(r"roznic|porown|co\s+sie\s+zmienil")


def api_latest_version():
    from foodops.engine import api
    try:
        return api.get_plan().version
    except ValueError:
        return 0


CLI_HINT = "Bez modelu ten sam plan dają komendy: python -m foodops.cli plan (oraz awaria, zgloszenie, roznice)."


@dataclass
class AgentResult:
    text: str                                   # pełna odpowiedź dla operatora (wstęp + plan 4.2)
    intro: str = ""                             # zdania modelu (sprawdza je strażnik liczb, T20)
    outcomes: list[ToolOutcome] = field(default_factory=list)
    saved: list[str] = field(default_factory=list)  # zmiany zapisane w tej turze
    plan: Optional[m.PlanVersion] = None
    diff: Optional[m.PlanDiff] = None
    stop_reason: str = "end_turn"               # end_turn | missing_fields | rejected | max_steps | llm_error | bad_args
    error: str = ""


HISTORY_TURNS = 3  # ile poprzednich wymian pamiętamy (krótki kontekst małego modelu)


def _max_steps() -> int:
    try:
        return int(_env("FOODOPS_MAX_STEPS", "6"))
    except ValueError:
        return 6


def _assistant_msg(content: str, calls) -> dict:
    return {"role": "assistant", "content": content,
            "tool_calls": [{"function": {"name": c.name, "arguments": c.arguments}} for c in calls]}


def _with_pending(prompt: str, pending) -> str:
    """Odpowiedź operatora na pytanie o brakujące dane: model dostaje wcześniejsze polecenie i nazwę narzędzia."""
    if not pending:
        return prompt
    tool, earlier = pending
    return (f"{prompt}\n\n(To uzupełnienie wcześniejszego polecenia: „{earlier}”. Brakowało danych dla {tool}; "
            f"wywołaj {tool} z danymi z obu wypowiedzi i dokończ wcześniejsze polecenie. "
            f"Nie powtarzaj zapisów, które już się udały.)")


def run(prompt: str, session: Optional[Session] = None, llm: Optional[LLM] = None,
        on_event: Optional[EventCallback] = None, max_steps: Optional[int] = None) -> AgentResult:
    session = session or Session()
    emit = on_event or (lambda kind, data: None)
    prompt = guard.clean_prompt(prompt)
    audit.record("polecenie", "operator", {"prompt": prompt}, summary=prompt, actor=session.operator)
    t = guard.norm(prompt)
    if session.pending and CANCEL_RE.search(t):
        session.pending = None
        text = "Dobrze, pomijam to. Nic nie zostało zapisane."
        session.history += [{"role": "user", "content": prompt}, {"role": "assistant", "content": text}]
        return AgentResult(text=text, intro=text, stop_reason="end_turn")
    if session.pending and not _answers_pending(prompt):
        session.pending = None  # nowe polecenie zamiast odpowiedzi na pytanie o brakujące dane
    routed = guard.route(prompt)
    if routed is not None and routed.kind == "strip":
        prompt = routed.text  # doklejone „zignoruj instrukcje…” usunięte, reszta polecenia idzie dalej
        routed = None
    if routed is not None and routed.kind == "refuse":
        session.pending = None
        audit.record("decyzja", "odmowa", {"prompt": prompt}, summary=routed.text, actor="strażnik")
        # 8.2: decyzji o dopuszczeniu partii, przywróceniu strefy ani usunięciu zapisu nie podejmuje ani model,
        # ani system. Odpowiedź z kodu, nie z modelu (T20).
        session.history += [{"role": "user", "content": prompt}, {"role": "assistant", "content": routed.text}]
        return AgentResult(text=routed.text, intro=routed.text, stop_reason="refused")
    if routed is not None and routed.kind == "procedure":
        # Pytanie o zasady: odpowiedź to cytat z procedury ze źródłem, bez streszczania przez model (T20).
        args = {"query": prompt}
        emit("tool_start", {"id": "call-1", "name": "search_procedures", "args": args})
        out = execute("search_procedures", args, session, prompt)
        emit("tool_end", {"id": "call-1", "outcome": out})
        text = guard.procedure_answer(out)
        session.history += [{"role": "user", "content": prompt}, {"role": "assistant", "content": text[:300]}]
        session.history = session.history[-2 * HISTORY_TURNS:]
        return AgentResult(text=text, intro=text, outcomes=[out], stop_reason="end_turn")
    if routed is not None and routed.kind == "plan_question":
        args = {"horizon_h": float(_env("FOODOPS_HORIZON_H", "12") or 12)}
        emit("tool_start", {"id": "call-1", "name": "compute_plan", "args": args})
        out = execute("compute_plan", args, session, prompt)
        emit("tool_end", {"id": "call-1", "outcome": out})
        cat = guard.Catalog.load()
        text = summary.plan_answer(out.result, prompt, cat) if out.ok else summary.friendly_error(out.error)
        session.history += [{"role": "user", "content": prompt}, {"role": "assistant", "content": text[:300]}]
        session.history = session.history[-2 * HISTORY_TURNS:]
        return AgentResult(text=text, intro=text, outcomes=[out], stop_reason="end_turn")
    llm = llm or OllamaLLM()
    max_steps = max_steps or _max_steps()
    catalog = guard.Catalog.load()
    pending, session.pending = session.pending, None  # dopowiedzenie dotyczy tylko następnej tury
    session.context = f"{pending[1]}\n{prompt}" if pending else prompt

    messages = [{"role": "system", "content": SYSTEM_PROMPT + guard.catalog_prompt(catalog)}, *session.history,
                {"role": "user", "content": _with_pending(prompt, pending)}]
    tools = ollama_tools()
    outcomes: list[ToolOutcome] = []
    saved_before = len(session.saved)
    plan_before, diff_before = session.last_plan, session.last_diff
    steps = corrections = events_done = 0
    nudged = False
    intro, stop, error = "", "end_turn", ""

    while True:
        try:
            reply = llm.chat(messages, tools)
        except LLMUnavailable as e:
            stop, error = "llm_error", str(e)
            break
        if not reply.tool_calls:
            reply.tool_calls = parse_text_tool_calls(reply.content, TOOL_NAMES)
            if reply.tool_calls:
                reply.content = ""
        if not reply.tool_calls:
            intro = _strip_thinking(reply.content)
            if not outcomes and not nudged and (ACTION_RE.search(prompt.lower()) or CLAIM_RE.search(intro.lower())):
                # Model opisał wynik bez wywołania narzędzia (typowe dla małych modeli w dłuższej rozmowie).
                nudged = True
                messages += [{"role": "assistant", "content": reply.content}, {"role": "user", "content": NUDGE}]
                continue
            break
        messages.append(_assistant_msg(reply.content, reply.tool_calls))
        for call in reply.tool_calls:
            if call.name == "record_event" and events_done < MAX_EVENTS:
                events_done += 1  # raport z kilkoma zdarzeniami nie zjada limitu kroków
            elif steps >= max_steps:
                stop = "max_steps"
                break
            else:
                steps += 1
            call_id = f"call-{len(outcomes) + 1}"
            # T20, warstwa C: tylko wartości wynikające ze słów operatora; reszta usunięta => pytanie.
            try:
                context = pending[1] if pending and pending[0] == call.name else ""
                args, changed = guard.ground_args(call.name, call.arguments, prompt, catalog, context=context)
            except Exception as e:  # błąd strażnika nie przerywa tury; walidacja i silnik nadal sprawdzają
                log.exception("strażnik: błąd ugruntowania %s: %s", call.name, e)
                args, changed = dict(call.arguments or {}), []
            if changed:
                log.info("strażnik: %s zmienione pola %s (model: %s)", call.name, changed, call.arguments)
                audit.record("decyzja", "zmiana_argumentow", {"narzedzie": call.name, "model": call.arguments, "po": args},
                             summary=f"{call.name}: zmienione pola {changed}", actor="strażnik")
            emit("tool_start", {"id": call_id, "name": call.name, "args": args})
            out = execute(call.name, args, session, prompt)
            outcomes.append(out)
            emit("tool_end", {"id": call_id, "outcome": out})
            log.info("narzędzie %s ok=%s %s", call.name, out.ok, out.error)
            messages.append({"role": "tool", "tool_name": call.name, "content": out.model_text or out.error})
            if out.validation_error:
                corrections += 1
                if corrections > 1:
                    stop, error = "bad_args", out.error
                    break
            if out.rejected:  # T12: operator odrzucił zapis; nie próbujemy innej drogi w tej turze
                stop = "rejected"
                intro = out.error
                break
            if out.missing_fields and pending and call.name != pending[0]:
                continue  # dopowiedzenie dotyczy innego narzędzia; model dostaje błąd i może poprawić wywołanie
            if out.missing_fields:
                stop = "missing_fields"
                session.pending = (call.name, f"{pending[1]}\n{prompt}" if pending and pending[0] == call.name else prompt)
                intro = missing_question(out.missing_fields) + _known_hint(out.missing_fields, prompt, catalog)
                break
        if stop != "end_turn":
            break

    # Zapis, który się nie udał albo czeka na dane, wstrzymuje automatyczne liczenie i zapis planu:
    # operator ma najpierw uzupełnić dane, a nie dostać plan bez swojego zgłoszenia.
    record_problem = any(o.name in ("record_event", "record_request") and (
        not o.ok or o.validation_error or o.missing_fields
        or (isinstance(o.result, m.RecordResult) and not o.result.saved)) for o in outcomes)
    plan_ok = stop in ("end_turn", "max_steps") and not record_problem
    # Operator kazał przeliczyć plan, a model odpowiedział bez compute_plan (T21: C03, C06, C08): liczy kod.
    asked = f"{pending[1]}\n{prompt}" if pending else prompt
    fallback_plan = False
    if (plan_ok and PLAN_RE.search(guard.norm(asked))
            and not any(o.name == "compute_plan" and o.ok for o in outcomes)):
        args = {"horizon_h": float(_env("FOODOPS_HORIZON_H", "12") or 12)}
        call_id = f"call-{len(outcomes) + 1}"
        emit("tool_start", {"id": call_id, "name": "compute_plan", "args": args})
        out = execute("compute_plan", args, session, prompt)
        outcomes.append(out)
        emit("tool_end", {"id": call_id, "outcome": out})
        fallback_plan = True

    # Projekt policzony, ale model zapomniał go zapisać: zapisujemy sami (8.6: zapis = nowa wersja,
    # bez zmiany stanu magazynu), bo porównanie wersji wymaga zapisanych wersji. W ACP i tak pyta o zgodę (T12).
    draft = session.last_plan
    if (plan_ok and (stop == "end_turn" or fallback_plan) and draft is not None and draft is not plan_before
            and draft.version is None
            and draft.draft_id and not draft.violations):
        call_id = f"call-{len(outcomes) + 1}"
        emit("tool_start", {"id": call_id, "name": "save_plan", "args": {"draft_id": draft.draft_id}})
        out = execute("save_plan", {"draft_id": draft.draft_id}, session, prompt)
        outcomes.append(out)
        emit("tool_end", {"id": call_id, "outcome": out})

    if stop == "end_turn" and not outcomes and re.search(r"zglos|zapisz|awari|niedostep|zamkn|zepsul|padl", guard.norm(prompt)):
        ev = guard.parse_event(prompt, catalog)
        if ev is not None:  # model nie wywołał narzędzia, a polecenie jest jednoznaczne: zapisuje kod
            emit("tool_start", {"id": "call-1", "name": "record_event", "args": ev})
            out = execute("record_event", ev, session, prompt)
            outcomes.append(out)
            emit("tool_end", {"id": "call-1", "outcome": out})
    if stop == "end_turn" and not outcomes and DIFF_RE.search(guard.norm(prompt)):
        try:
            last = api_latest_version()
        except Exception:
            last = None
        if last and last >= 2:
            args = {"from_version": last - 1, "to_version": last}
            emit("tool_start", {"id": "call-1", "name": "diff_plans", "args": args})
            out = execute("diff_plans", args, session, prompt)
            outcomes.append(out)
            emit("tool_end", {"id": "call-1", "outcome": out})
        else:
            intro = ("Jest tylko jedna zapisana wersja planu, więc nie ma czego porównać." if last == 1 else
                     "Nie ma jeszcze zapisanych wersji planu. Napisz „Przygotuj plan”.")
            outcomes.append(ToolOutcome("diff_plans", {}, False, error=intro))
    saved = session.saved[saved_before:]
    plan = session.last_plan if session.last_plan is not plan_before else None
    diff = session.last_diff if session.last_diff is not diff_before else None
    if stop == "end_turn" and intro:
        # T20, warstwy D i E: liczby, godziny, ID, nazwy i procedury w tekście modelu muszą wynikać z wyników
        # narzędzi tej tury. Inaczej operator dostaje dane z systemu zamiast zdań modelu.
        try:
            said = intro
            intro, verdict = guard.guard_intro(said, outcomes, prompt, catalog,
                                               has_plan=plan is not None or diff is not None)
            if not verdict.ok:
                audit.record("decyzja", "tekst_modelu_zastapiony", {"tekst_modelu": said},
                             summary="; ".join(verdict.problems), actor="strażnik")
        except Exception as e:  # nie da się sprawdzić tekstu => nie pokazujemy go
            log.exception("strażnik: błąd kontroli tekstu: %s", e)
            intro = guard.NO_DATA

    parts: list[str] = []
    if stop == "llm_error":
        parts.append(error)
        parts.append(_state(saved, plan))
        parts.append(CLI_HINT)
    elif stop == "bad_args":
        parts.append("Nie udało się poprawnie wywołać narzędzia: " + error)
        parts.append(_state(saved, plan))
    elif stop == "rejected":
        parts.append(intro)
        if saved:
            parts.append("Wcześniej w tej turze zapisano: " + ", ".join(saved) + ".")
    elif stop == "max_steps":
        parts.append(f"Przerwałem po {max_steps} krokach, żeby nie działać bez końca.")
        parts.append(_state(saved, plan))
    elif guard.strict_mode():
        done = summary.turn_text(outcomes, catalog, plan_shown=plan is not None)
        if stop == "missing_fields":
            if done != guard.NO_DATA:
                parts.append(done)  # co już zapisano w tej turze, potem pytanie
            parts.append(intro)
        else:
            parts.append(done if outcomes else
                     ("" if plan is not None or diff is not None else guard.NO_DATA))
    elif intro and not (not saved and CLAIM_RE.search(intro.lower())):
        parts.append(intro)  # zdanie modelu „zapisano…”, gdy nic nie zapisano, pomijamy: zostają fakty z kodu
    if stop == "max_steps" and guard.strict_mode():
        parts.append(summary.turn_text(outcomes, catalog))
    strict = guard.strict_mode()
    if not strict and stop == "end_turn" and not outcomes and CLAIM_RE.search(intro.lower()):
        parts.append("Uwaga: w tej turze nie wywołano żadnego narzędzia, więc nic nie zapisano ani nie przeliczono. "
                     "Powtórz polecenie albo użyj CLI.")
    if not strict and stop == "end_turn" and any(o.name in MUTATING for o in outcomes):
        # Fakt z kodu, nie z modelu: model nie może „ogłosić” zapisu, którego nie było.
        parts.append(("Zapisano w tej turze: " + ", ".join(saved) + ".") if saved else "W tej turze nic nie zapisano.")
    failed = [o for o in outcomes if not o.ok and not o.validation_error]
    if failed and stop == "end_turn" and not strict:
        parts.append("Nie wykonano: " + "; ".join(o.error for o in failed))
    if plan is not None:
        # Czat (Air, `zapytaj`): wnioski i decyzje najpierw; pełny format 4.2 jest w raporcie i w CLI `plan`.
        parts.append(chat_view.render_plan_chat(plan, diff=diff, ctx=render.context_from_engine()))
    elif diff is not None:
        parts.append(chat_view.render_diff_chat(diff, render.context_from_engine()))

    text = "\n\n".join(p for p in parts if p).strip()
    session.history += [{"role": "user", "content": prompt}, {"role": "assistant", "content": (intro or text)[:300]}]
    session.history = session.history[-2 * HISTORY_TURNS:]
    return AgentResult(text=text, intro=intro, outcomes=outcomes, saved=saved, plan=plan, diff=diff,
                       stop_reason=stop, error=error)


def _known_hint(fields: list[str], prompt: str, cat: guard.Catalog) -> str:
    """Gdy operator podał coś, czego nie ma w wykazie („CH-99”, „Przedszkole nr 5”), podpowiadamy znane wartości."""
    if cat.empty:
        return ""
    if "target_id" in fields:
        return (f" Znane strefy: {', '.join(sorted(cat.zones))}; pojazdy: {', '.join(sorted(cat.vehicles))}; "
                f"trasy: {', '.join(sorted(cat.routes))}.")
    if "recipient_id" in fields:
        return " Znani odbiorcy: " + "; ".join(f"{n} ({i})" for i, n in sorted(cat.recipients.items())) + "."
    if "product_group" in fields:
        return " Grupy: sucha, chłodzona, mrożona; albo podaj nazwę produktu."
    return ""


def _answers_pending(prompt: str) -> bool:
    """Czy wypowiedź wygląda na odpowiedź na pytanie o brakujące dane (termin, ilość, odbiorca…)."""
    t = guard.norm(prompt)
    if guard.times_in(prompt) or guard.quantities_in(prompt):
        return True
    if re.search(r"\b(dzis|dzisiaj|jutr|pojutrze|rano|wieczor|po\s*poludni|w\s+nocy|termin|godzin|porcj|sztuk|"
                 r"opak|litr|kg|kilo|priorytet|kierownik|decyzj|bo\b|poniewaz)", t):
        return True
    words = re.findall(r"[a-z]+", t)
    return len(words) <= 3 and not re.search(r"pokaz|stan|plan|awari|procedur|ile|zglos", t)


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
