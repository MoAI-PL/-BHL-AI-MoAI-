"""Wykonanie narzędzi agenta: walidacja argumentów i wywołanie `foodops/engine/api.py`. T19.

Model dostaje zwięzły wynik (JSON), a pętla zachowuje pełne obiekty (plan, różnice) do renderowania.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta
from enum import Enum
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from pydantic import BaseModel, ValidationError

from foodops import audit
from foodops.agent.tools_spec import TOOLS_BY_NAME
from foodops.domain import models as m
from foodops.engine import api

# Polskie tytuły i rodzaje dla IDE (ACP tool_call, T10).
TITLES = {
    "get_inventory": "Odczyt zapasów",
    "search_procedures": "Szukam w procedurach",
    "record_event": "Zapis zdarzenia",
    "record_request": "Zapis zgłoszenia",
    "compute_plan": "Obliczenie planu",
    "save_plan": "Zapis wersji planu",
    "get_plan": "Odczyt planu",
    "diff_plans": "Porównanie wersji planu",
}
KINDS = {
    "get_inventory": "read", "search_procedures": "search", "record_event": "edit", "record_request": "edit",
    "compute_plan": "think", "save_plan": "edit", "get_plan": "read", "diff_plans": "read",
}

# Nazwy pól po polsku do pytań o brakujące dane (8.7).
FIELD_PL = {
    "recipient_id": "odbiorca", "product_id": "produkt", "product_group": "produkt albo grupa produktów",
    "qty": "ilość", "unit": "jednostka", "due": "termin dostawy", "priority": "priorytet",
    "kind": "rodzaj zdarzenia", "target_id": "czego dotyczy (strefa, pojazd albo trasa)", "by": "kto zgłasza",
    "ts": "czas zdarzenia",
}

FIELD_ACC = {
    "recipient_id": "odbiorcę", "product_id": "produkt", "product_group": "produkt albo grupę produktów",
    "qty": "ilość (liczbę większą od zera)", "unit": "jednostkę (szt., op., kg, l albo porcje)",
    "due": "termin dostawy (dzień i godzinę, np. „dziś 18:00”)", "priority": "priorytet",
    "kind": "rodzaj zdarzenia", "target_id": "czego dotyczy (strefę, pojazd albo trasę)", "by": "kto zgłasza",
    "ts": "czas zdarzenia", "priority_reason": "kto podnosi priorytet i dlaczego (np. „decyzja kierownika zmiany "
    "Jana Kowalskiego, bo …”)",
}
FIELD_PL["priority_reason"] = "uzasadnienie podniesienia priorytetu (kto i dlaczego)"

MAX_RESULT_CHARS = 6000  # ok. 2 tys. tokenów; kontekst modelu to 8192

MUTATING = {"record_event", "record_request", "save_plan"}

# Małe modele piszą wartości słownikowe po polsku („żywność sucha”, „porcji”). Mapujemy je na kontrakt
# przed walidacją; nieznane wartości zostają i walidacja zwraca błąd do poprawki.
_PL = str.maketrans("ąćęłńóśźż", "acelnoszz")
_ENUM_HINTS = {
    "product_group": [("mroz", "mrozona"), ("chlodz", "chlodzona"), ("such", "sucha")],
    "unit": [("porcj", "porcje"), ("sztuk", "szt."), ("szt", "szt."), ("opak", "op."), ("op", "op."),
             ("kilo", "kg"), ("kg", "kg"), ("litr", "l")],
    "kind": [("vehicle", "vehicle_unavailable"), ("pojazd", "vehicle_unavailable"), ("auto", "vehicle_unavailable"),
             ("samoch", "vehicle_unavailable"), ("route", "route_closed"), ("drog", "route_closed"),
             ("tras", "route_closed"), ("zone", "zone_failure"), ("chlodn", "zone_failure"), ("stref", "zone_failure"),
             ("awari", "zone_failure")],
}


_TIME_RE = re.compile(r"\b(jutr|dzis|wczoraj|dzisiaj|rano|wieczor|poludni|godz|pojutrze|w nocy|za \d|teraz|natychmiast|"
                      r"termin|do konca dnia|grudni|stycz)")


def _plan_now() -> datetime:
    try:
        return api.now()
    except Exception:
        return datetime.now()


def _check_due(args: dict, prompt: str) -> dict:
    """Termin bierzemy tylko wtedy, gdy operator go podał (8.7: nie zgadujemy).
    Godzina „18:00” bez daty = dzisiaj według czasu planu. Termin wymyślony przez model usuwamy:
    silnik zwróci missing_fields, a agent zapyta operatora."""
    due = args["due"]
    text = prompt.lower().translate(_PL)
    if isinstance(due, str) and re.fullmatch(r"\d{1,2}:\d{2}", due.strip()):
        h, mi = map(int, due.strip().split(":"))
        due = _plan_now().replace(hour=h, minute=mi, second=0, microsecond=0).isoformat()
        args["due"] = due
    try:
        dt = datetime.fromisoformat(str(due))
    except ValueError:
        return args  # walidacja zgłosi błędny format
    # Małe modele mylą datę (np. rok 2023). Dzień liczymy z czasu planu, godzinę bierzemy od modelu.
    now = _plan_now()
    from foodops.agent import guard  # import lokalny: guard importuje ten moduł
    clause = guard._clause_for(prompt, args.get("qty"))
    if clause and guard._DATE_HINT.search(guard.norm(clause)):
        text = guard.norm(clause)  # „…na 18:00, a jutro o 9:00 DPS…”: dzień z fragmentu tego zgłoszenia
    elif clause and any(guard._DATE_HINT.search(guard.norm(c)) and guard.quantities_in(c)
                        for c in guard._CLAUSE_SPLIT.split(guard.clean_prompt(prompt))
                        if c and c.strip() and guard.norm(c) != guard.norm(clause)):
        text = "dzis"  # słowo dnia należy do innego zgłoszenia w tym poleceniu
    shift = (2 if "pojutrze" in text else 1 if "jutr" in text else -1 if "wczoraj" in text
             else 0 if ("dzis" in text or dt.date() < now.date()) else None)
    if shift is not None:
        dt = datetime.combine(now.date() + timedelta(days=shift), dt.time())
        args["due"] = dt.isoformat()
    mentioned = _TIME_RE.search(text) or re.search(rf"(?<!\d)0?{dt.hour}(?!\d)", text) \
        or re.search(rf"(?<!\d)0?{dt.day}(?!\d)", text)
    if not mentioned:
        from foodops.agent import guard  # słownie: „na osiemnastą” (import lokalny: guard importuje ten moduł)
        mentioned = (dt.hour, dt.minute) in guard.times_in(prompt)
    if not mentioned:
        args.pop("due")
    return args


def _normalize(args: dict) -> dict:
    for key, hints in _ENUM_HINTS.items():
        v = args.get(key)
        if isinstance(v, str):
            low = v.strip().lower().translate(_PL)
            if key == "unit" and low in ("l", "kg", "szt.", "op.", "porcje"):
                continue
            for needle, value in hints:
                if needle in low:
                    args[key] = value
                    break
    for key in [k for k, v in args.items() if v in ("", None)]:
        args.pop(key)  # puste pola = brak danych (silnik zwróci missing_fields), a nie błąd typu
    return args


@dataclass
class Session:
    """Stan jednej rozmowy (jedna sesja ACP albo jedno uruchomienie CLI)."""
    operator: str = "operator"
    history: list[dict] = field(default_factory=list)
    drafts: dict[str, m.PlanVersion] = field(default_factory=dict)
    last_plan: Optional[m.PlanVersion] = None
    last_diff: Optional[m.PlanDiff] = None
    saved: list[str] = field(default_factory=list)  # opisy zapisanych zmian, np. „zdarzenie E-003”
    # T12: zgoda operatora przed zapisem (ACP: session/request_permission). None = bez pytania (CLI, testy).
    # Dostaje nazwę narzędzia, argumenty po walidacji i podgląd zmiany; zwraca True = „Zapisz”.
    approve: Optional[Callable[[str, dict, str], bool]] = None
    # Narzędzie, które w poprzedniej turze czekało na brakujące dane (np. termin), i polecenie z tamtej tury.
    # Tylko dla niego strażnik bierze wartości z wcześniejszego polecenia (dopowiedzenie „dziś do 18:00”).
    pending: Optional[tuple[str, str]] = None
    context: str = ""  # polecenie z poprzedniej tury + bieżące (dopowiedzenie), ustawia pętla


@dataclass
class ToolOutcome:
    name: str
    args: dict[str, Any]
    ok: bool
    result: Any = None              # obiekt z api (pydantic albo lista)
    error: str = ""                 # komunikat dla modelu i operatora
    model_text: str = ""            # to, co trafia do modelu jako wynik narzędzia
    missing_fields: list[str] = field(default_factory=list)
    validation_error: bool = False
    rejected: bool = False          # T12: operator odrzucił zapis, nic nie zmieniono
    locations: list[dict] = field(default_factory=list)  # {"path", "line"} dla IDE
    unchanged: bool = False         # save_plan: plan identyczny z ostatnią wersją, nowej wersji nie ma

    @property
    def title(self) -> str:
        return TITLES.get(self.name, self.name)

    @property
    def kind(self) -> str:
        return KINDS.get(self.name, "other")


def _dump(obj: Any) -> Any:
    if isinstance(obj, BaseModel):
        return obj.model_dump(mode="json", by_alias=True, exclude_none=True)
    if isinstance(obj, list):
        return [_dump(x) for x in obj]
    return obj


def _json_default(o: Any) -> Any:
    if isinstance(o, Enum):
        return o.value
    if isinstance(o, (datetime, date)):
        return o.isoformat(timespec="minutes") if isinstance(o, datetime) else o.isoformat()
    return str(o)


def _n(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


def _compact(obj: Any) -> str:
    text = json.dumps(_dump(obj), ensure_ascii=False, separators=(",", ":"), default=_json_default)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "…(SKRÓCONO: nie widzisz wszystkiego; zawęź wywołanie, np. product_id albo zone_id)"
    return text


def idempotency_key(name: str, args: dict, prompt: str) -> str:
    """Ten sam zapis z tego samego polecenia => ten sam klucz (powtórka nic nie dubluje, 8.7)."""
    core = {k: v for k, v in args.items() if k not in ("idempotency_key", "note", "by")}
    raw = json.dumps([name, core, prompt.strip().lower()], ensure_ascii=False, sort_keys=True, default=str)
    return name[:3] + "-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _plan_summary(plan: m.PlanVersion) -> dict:
    return {
        "draft_id": plan.draft_id, "version": plan.version, "kursy": len(plan.trips),
        "pozycje_kompletacji": len(plan.picks), "wstrzymane": len(plan.holds), "braki": len(plan.shortages),
        "nie_potwierdzono": len(plan.unconfirmed), "naruszenia": [v.message for v in plan.violations],
    }


def execute(name: str, raw_args: dict, session: Session, prompt: str = "") -> ToolOutcome:
    with audit.acting_as(f"agent ({session.operator})"):
        try:
            out = _execute(name, raw_args, session, prompt)
        except Exception as e:  # ostatnia siatka: operator dostaje komunikat, pętla działa dalej
            out = ToolOutcome(name, dict(raw_args or {}), False, error=f"Błąd przy obsłudze {name}: {e}")
            audit.record("blad", name, out.args, ok=False, summary=out.error)
        if out.validation_error:  # takie wywołanie nie dochodzi do silnika, więc zapisujemy je tutaj
            audit.record("odrzucone", name, out.args, ok=False, summary=out.error)
        return out


def _execute(name: str, raw_args: dict, session: Session, prompt: str = "") -> ToolOutcome:
    spec = TOOLS_BY_NAME.get(name)
    if spec is None:
        return ToolOutcome(name, raw_args, False, error=f"Nie ma narzędzia {name}. Dostępne: {', '.join(TOOLS_BY_NAME)}.",
                           validation_error=True)
    # Nieznane pola (model dopisuje np. product_group do get_inventory) pomijamy zamiast odrzucać całe wywołanie.
    args = _normalize({k: v for k, v in dict(raw_args or {}).items() if k in spec.args.model_fields})
    if name == "record_request" and "due" in args:
        args = _check_due(args, session.context or prompt)
    if name == "record_request" and "priorytet" not in (session.context or prompt).lower():
        args.pop("priority", None)  # ZALOZENIA 7: priorytet zmienia tylko wyraźne polecenie; domyślnie priorytet odbiorcy
    if name == "record_request" and args.get("priority") not in (None, "") and args.get("recipient_id"):
        said = (session.context or prompt).lower().translate(_PL)
        base = _default_priority(str(args["recipient_id"]))
        try:
            higher = base is not None and int(args["priority"]) < base
        except (TypeError, ValueError):
            higher = False
        if higher and not (re.search(r"\b(bo|poniewaz|gdyz|z\s+powodu|ze\s+wzgledu|aby|zeby)\b", said)
                           and re.search(r"kierownik|decyzj|polecil|polecenie|zarzadzil|zgod", said)):
            return ToolOutcome(name, args, True, missing_fields=["priority_reason"],
                               model_text='{"saved":false,"missing_fields":["priority_reason"]}')
    if "idempotency_key" in spec.args.model_fields:
        args["idempotency_key"] = idempotency_key(name, args, prompt)
    if name == "diff_plans" and session.last_plan is not None and session.last_plan.version:
        # T37: model często woła porównanie bez wersji; domyślnie ostatnia zapisana i poprzednia (z kodu, nie z modelu)
        to_v = args.setdefault("to_version", session.last_plan.version)
        args.setdefault("from_version", max(1, int(to_v) - 1))
    if name == "record_event" and not args.get("by"):
        args["by"] = session.operator
    try:
        parsed = spec.args.model_validate(args)
    except ValidationError as e:
        errs = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'argumenty'}: {x['msg']}" for x in e.errors())
        return ToolOutcome(name, args, False, error=f"Błędne argumenty {name}: {errs}. Popraw i wywołaj ponownie.",
                           validation_error=True)

    call = {k: getattr(parsed, k) for k in spec.args.model_fields}
    if name == "save_plan":  # model podaje tylko draft_id; silnik dostaje oryginalny projekt
        draft = session.drafts.get(parsed.draft_id)
        if draft is None:
            return ToolOutcome(name, args, False, validation_error=True,
                               error=f"Nie znam projektu {parsed.draft_id}. Najpierw wywołaj compute_plan i użyj jego draft_id.")
        if draft.version is not None:
            return ToolOutcome(name, args, True, result=None,
                               model_text=f'{{"saved":true,"version":{draft.version},"uwaga":"ten projekt jest już zapisany"}}')
        same = _same_as_latest(draft)
        if same is not None:
            draft.version = same
            session.last_plan = draft
            out = ToolOutcome(name, args, True, result=m.SavePlanResult(saved=False, version=same),
                              model_text=f'{{"saved":false,"version":{same},"uwaga":"plan bez zmian, nie zapisano nowej wersji"}}')
            out.unchanged = True
            return out
        call = {"plan": draft}

    if name in MUTATING and session.approve is not None and _needs_approval(name, call):
        preview = change_preview(name, call)
        if not session.approve(name, call, preview):
            audit.record("zgoda", name, args, ok=False, summary=f"operator odrzucił: {preview}", actor=session.operator)
            return ToolOutcome(name, args, False, rejected=True,
                               error="Operator odrzucił zapis. Niczego nie zmieniono.")
        audit.record("zgoda", name, args, summary=f"operator zatwierdził: {preview}", actor=session.operator)

    try:
        result = getattr(api, name)(**call)
    except api.NotImplementedYet as e:
        return ToolOutcome(name, args, False, error=f"Funkcja silnika jeszcze niegotowa ({e.task}). Nie mogę tego teraz wykonać.")
    except Exception as e:  # błąd silnika: model i operator dostają komunikat, nie wyjątek
        return ToolOutcome(name, args, False, error=f"Błąd silnika w {name}: {e}")

    out = ToolOutcome(name, args, True, result=result)
    if isinstance(result, m.RecordResult):
        out.missing_fields = list(result.missing_fields)
        if result.saved and not result.duplicate:
            session.saved.append(f"{'zdarzenie' if name == 'record_event' else 'zgłoszenie'} {result.record_id}")
        out.model_text = _compact(result)
    elif isinstance(result, m.PlanVersion):
        if name == "compute_plan":
            if not result.draft_id:
                result.draft_id = f"D{len(session.drafts) + 1}"
            session.drafts[result.draft_id] = result
        session.last_plan = result
        out.model_text = _compact(_plan_summary(result))
    elif isinstance(result, m.SavePlanResult):
        if result.saved:
            session.saved.append(f"plan v{result.version}")
            if session.last_plan is not None:
                session.last_plan.version = result.version
        session.last_diff = result.diff
        out.model_text = _compact({"saved": result.saved, "version": result.version,
                                   "zmiany": len(result.diff.changes) if result.diff else 0,
                                   "naruszenia": [v.message for v in result.violations]})
    elif isinstance(result, m.InventoryResult):
        # Tabela zamiast JSON-a na partię: 3× krócej, cały magazyn demo mieści się bez ucinania.
        # Sumy liczy kod: na pytanie „ile mamy X” model nie musi dodawać partii (i się nie pomyli).
        totals: dict[str, list] = {}
        for x in result.lots:
            if x.lot.status == m.LotStatus.AVAILABLE:
                t = totals.setdefault(x.lot.product_id, [0.0, _json_default(x.lot.unit), []])
                t[0] += x.available_qty
                t[2].append(x.lot.lot_id)
        out.model_text = _compact({
            "dostepne_wg_produktu": {p: f"{_n(q)} {u} w partiach {', '.join(ls)}" for p, (q, u, ls) in totals.items()},
            "czas_danych": result.data_as_of, "czas_planu": result.plan_now,
            "partie_kolumny": "partia|produkt|dostepne|zarezerwowane|jednostka|termin|miejsce|status",
            "partie": [f"{x.lot.lot_id}|{x.lot.product_id}|{_n(x.available_qty)}|{_n(x.reserved_qty)}|"
                       f"{_json_default(x.lot.unit)}|{x.lot.best_before}|{x.lot.location_id}|{_json_default(x.lot.status)}"
                       for x in result.lots],
            "pomiary_kolumny": "strefa|czas|temp_c|zrodlo",
            "pomiary": [f"{r.zone_id}|{r.ts:%Y-%m-%d %H:%M}|{_n(r.temp_c)}|{_json_default(r.source)}"
                        for r in result.measurements[-20:]],
        })
    elif isinstance(result, m.PlanDiff):
        session.last_diff = result
        out.model_text = _compact(result)
    else:
        if name == "search_procedures":
            out.locations = [{"path": h.path, "line": h.line} for h in result]
        if isinstance(result, m.InventoryResult):
            # Słowniki są dla raportu (render 4.2); model zna nazwy z katalogu w prompcie, a kontekst jest mały.
            result = result.model_copy(update={k: [] for k in ("products", "recipients", "vehicles", "routes",
                                                               "requests")})
        out.model_text = _compact(result)
    return out


def _default_priority(recipient_id: str) -> Optional[int]:
    try:
        from foodops.db.connection import connect, database_path
        with connect(database_path()) as db:
            row = db.execute("SELECT priority FROM recipients WHERE recipient_id = ? COLLATE NOCASE",
                             (recipient_id,)).fetchone()
        return int(row[0]) if row else None
    except Exception:
        return None


def _same_as_latest(draft: m.PlanVersion) -> Optional[int]:
    """Numer ostatniej zapisanej wersji, jeśli projekt niczym się od niej nie różni (wtedy nie dublujemy wersji)."""
    try:
        from foodops.engine import versions
        latest = api.get_plan()
        if latest is None or latest.version is None:
            return None
        if latest.data_as_of != draft.data_as_of or latest.horizon_h != draft.horizon_h:
            return None
        if versions.compare(latest, draft.model_copy(update={"version": latest.version + 1})).changes:
            return None
        return latest.version
    except Exception:
        return None


def _needs_approval(name: str, call: dict) -> bool:
    """Nie pytamy o zgodę, gdy silnik i tak niczego nie zapisze (brak wymaganych pól => pytanie o dane, 8.7)."""
    if name == "record_request":
        return all(call.get(k) not in (None, "") for k in ("recipient_id", "qty", "due")) and             bool(call.get("product_id") or call.get("product_group"))
    if name == "record_event":
        return bool(call.get("kind")) and bool(call.get("target_id"))
    return True


EVENT_PL = {"zone_failure": "awaria strefy", "vehicle_unavailable": "pojazd niedostępny", "route_closed": "zamknięta trasa"}


def change_preview(name: str, call: dict) -> str:
    """Krótki podgląd zmiany po polsku do prośby o zgodę (Air pokazuje tylko tytuł). Wartości z argumentów i planu."""
    def v(x: Any) -> str:
        x = getattr(x, "value", x)
        return x.strftime("%Y-%m-%d %H:%M") if isinstance(x, datetime) else str(x)

    if name == "save_plan":
        plan = call["plan"]
        return (f"Zapisać plan jako nową wersję? Kursy: {len(plan.trips)}, braki: {len(plan.shortages)}, "
                f"wstrzymane partie: {len(plan.holds)}. Stan magazynu się nie zmienia.")
    if name == "record_event":
        kind = v(call.get("kind"))
        who = f" (zgłasza: {v(call['by'])})" if call.get("by") else ""
        return f"Zapisać zdarzenie: {EVENT_PL.get(kind, kind)} {v(call.get('target_id'))}{who}?"
    what = v(call.get("product_id") or call.get("product_group"))
    unit = f" {v(call['unit'])}" if call.get("unit") else ""
    due = f", termin {v(call['due'])}" if call.get("due") else ""
    prio = f", priorytet {v(call['priority'])}" if call.get("priority") is not None else ""
    return f"Zapisać zgłoszenie: {v(call.get('recipient_id'))}, {v(call.get('qty'))}{unit} {what}{due}{prio}?"


def missing_question(fields: list[str]) -> str:
    names = [FIELD_PL.get(f, f) for f in fields]
    if fields == ["priority_reason"]:
        return ("Podniesienie priorytetu wymaga decyzji kierownika zmiany (PRC-ZG-001 §5.3). Podaj "
                + FIELD_ACC["priority_reason"] + ", a zapiszę zgłoszenie.")
    ask = FIELD_ACC.get(fields[0], names[0]) if len(fields) == 1 else ", ".join(FIELD_ACC.get(f, FIELD_PL.get(f, f))
                                                                                 for f in fields)
    return "Brakuje danych: " + ", ".join(names) + ". Podaj " + ask + ", a zapiszę i przeliczę plan."
