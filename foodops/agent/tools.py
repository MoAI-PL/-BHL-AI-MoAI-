"""Wykonanie narzędzi agenta: walidacja argumentów i wywołanie `foodops/engine/api.py`. T19.

Model dostaje zwięzły wynik (JSON), a pętla zachowuje pełne obiekty (plan, różnice) do renderowania.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Optional

from pydantic import BaseModel, ValidationError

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

MAX_RESULT_CHARS = 3500

MUTATING = {"record_event", "record_request", "save_plan"}

# Małe modele piszą wartości słownikowe po polsku („żywność sucha”, „porcji”). Mapujemy je na kontrakt
# przed walidacją; nieznane wartości zostają i walidacja zwraca błąd do poprawki.
_PL = str.maketrans("ąćęłńóśźż", "acelnoszz")
_ENUM_HINTS = {
    "product_group": [("mroz", "mrozona"), ("chlodz", "chlodzona"), ("such", "sucha")],
    "unit": [("porcj", "porcje"), ("sztuk", "szt."), ("szt", "szt."), ("opak", "op."), ("op", "op."),
             ("kilo", "kg"), ("kg", "kg"), ("litr", "l")],
    "kind": [("zone", "zone_failure"), ("chlodn", "zone_failure"), ("stref", "zone_failure"), ("awari", "zone_failure"),
             ("vehicle", "vehicle_unavailable"), ("pojazd", "vehicle_unavailable"),
             ("route", "route_closed"), ("drog", "route_closed"), ("tras", "route_closed")],
}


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
    locations: list[dict] = field(default_factory=list)  # {"path", "line"} dla IDE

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


def _compact(obj: Any) -> str:
    text = json.dumps(_dump(obj), ensure_ascii=False, separators=(",", ":"))
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "…(skrócono; pełne dane pokaże system)"
    return text


def idempotency_key(name: str, args: dict, prompt: str) -> str:
    """Ten sam zapis z tego samego polecenia => ten sam klucz (powtórka nic nie dubluje, 8.7)."""
    core = {k: v for k, v in args.items() if k != "idempotency_key"}
    raw = json.dumps([name, core, prompt.strip().lower()], ensure_ascii=False, sort_keys=True, default=str)
    return name[:3] + "-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _plan_summary(plan: m.PlanVersion) -> dict:
    return {
        "draft_id": plan.draft_id, "version": plan.version, "kursy": len(plan.trips),
        "pozycje_kompletacji": len(plan.picks), "wstrzymane": len(plan.holds), "braki": len(plan.shortages),
        "nie_potwierdzono": len(plan.unconfirmed), "naruszenia": [v.message for v in plan.violations],
    }


def execute(name: str, raw_args: dict, session: Session, prompt: str = "") -> ToolOutcome:
    spec = TOOLS_BY_NAME.get(name)
    if spec is None:
        return ToolOutcome(name, raw_args, False, error=f"Nie ma narzędzia {name}. Dostępne: {', '.join(TOOLS_BY_NAME)}.",
                           validation_error=True)
    args = _normalize(dict(raw_args or {}))
    if "idempotency_key" in spec.args.model_fields:
        args["idempotency_key"] = idempotency_key(name, args, prompt)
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
        call = {"plan": draft}

    try:
        result = getattr(api, name)(**call)
    except api.NotImplementedYet as e:
        return ToolOutcome(name, args, False, error=f"Funkcja silnika jeszcze niegotowa ({e.task}). Nie mogę tego teraz policzyć.")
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
    elif isinstance(result, m.PlanDiff):
        session.last_diff = result
        out.model_text = _compact(result)
    else:
        if name == "search_procedures":
            out.locations = [{"path": h.path, "line": h.line} for h in result]
        out.model_text = _compact(result)
    return out


def missing_question(fields: list[str]) -> str:
    names = [FIELD_PL.get(f, f) for f in fields]
    return "Brakuje danych: " + ", ".join(names) + ". Podaj " + (names[0] if len(names) == 1 else "te informacje") + \
        ", a zapiszę i przeliczę plan."
