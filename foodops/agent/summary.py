"""Tekst dla operatora ułożony przez kod z wyników narzędzi tej tury (tryb ścisły, domyślny).

Model wybiera narzędzia, ale żadne jego zdanie nie trafia do operatora: każda informacja tutaj pochodzi
z wyniku silnika. Dzięki temu agent nie może „ogłosić” zapisu, którego nie było, ani przeczyć planowi.
"""
from __future__ import annotations

import re

from typing import Optional

from foodops.agent import guard, render
from foodops.agent.tools import EVENT_PL, ToolOutcome
from foodops.domain import models as m

_PLAN_TOOLS = ("compute_plan", "save_plan")


def _val(x) -> str:
    return str(getattr(x, "value", x))


def _who(cat: guard.Catalog, rid: Optional[str]) -> str:
    return cat.recipients.get(rid or "", rid or "?")


def _what(cat: guard.Catalog, args: dict) -> str:
    if args.get("product_id"):
        return cat.products.get(str(args["product_id"]), str(args["product_id"]))
    group = _val(args.get("product_group", ""))
    return {"sucha": "żywność sucha", "chlodzona": "żywność chłodzona", "mrozona": "żywność mrożona"}.get(group, group)


def _due(x) -> str:
    try:
        from datetime import datetime
        dt = x if isinstance(x, datetime) else datetime.fromisoformat(str(x))
        return f"{dt:%d.%m %H:%M}"
    except (TypeError, ValueError):
        return str(x)


def friendly_error(err: str) -> str:
    e = err or ""
    if "Brak zapisanych wersji planu" in e:
        return "Nie ma jeszcze zapisanego planu. Napisz „Przygotuj plan”, a policzę go."
    if "Nie znaleziono planu v" in e:
        return "Nie ma takiej wersji planu. Listę wersji pokaże polecenie „Pokaż wersje planu” albo CLI `wersje`."
    if "horizon_h" in e:
        return "Horyzont planu musi mieć od kilku minut do 48 godzin. Podaj horyzont w tym zakresie."
    if "Operator odrzucił" in e:
        return "Odrzuciłeś zapis. Niczego nie zmieniono."
    if "qty" in e and "greater than" in e:
        return "Nie zapisano: ilość musi być liczbą większą od zera. Podaj ilość jeszcze raz."
    if "Błędne argumenty" in e and "Input should" in e:
        from foodops.agent.tools import FIELD_PL
        pola = ", ".join(sorted({FIELD_PL.get(f, f) for f in re.findall(r"^\s*(\w+)\s*$", e, re.M)})) or "dane"
        return f"Nie zapisano: nie rozumiem pola {pola}. Podaj je jeszcze raz wprost (np. „20 l”, „dziś 18:00”)."
    return e.replace("Błąd silnika w ", "Nie udało się: ").replace("Błędne argumenty ", "Nie rozumiem danych dla ")


def plan_answer(plan: m.PlanVersion, prompt: str, cat: guard.Catalog) -> str:
    """„Czy dowieziemy mleko do DPS?”: odpowiedź z projektu planu (niezapisanego), tylko liczby z silnika."""
    ctx = render.context_from_engine()
    men = cat.mentions(prompt)
    rec, prods = men["recipient"], men["product"]
    t = guard.norm(prompt)
    group = next((g for g, rx in guard._GROUP_WORDS.items() if __import__("re").search(rx, t)), None)

    def wanted(req: m.Request) -> bool:
        if rec and req.recipient_id not in rec:
            return False
        if prods and req.product_id not in prods:
            return False
        if group and not prods:
            pg = req.product_group.value if req.product_group else (
                ctx.products[req.product_id].group.value if req.product_id in ctx.products else None)
            if pg != group:
                return False
        return True

    reqs = [r for r in ctx.requests.values() if wanted(r)]
    if not reqs:
        who = ", ".join(cat.recipients.get(r, r) for r in sorted(rec)) or "tego odbiorcy"
        return (f"Nie ma zapisanego zgłoszenia pasującego do pytania ({who}). Plan wydaje tylko na zgłoszenia: "
                "zapisz je (kto, co, ile, na kiedy), a policzę, czy zdążymy.")
    trips = {tr.trip_id: tr for tr in plan.trips}
    short = {s.request_id: s for s in plan.shortages}
    lines = ["Według projektu planu policzonego teraz (niezapisany, dane z eksportu "
             f"{plan.data_as_of:%H:%M}):"]
    for r in sorted(reqs, key=lambda x: (x.due, x.request_id)):
        what = (ctx.products[r.product_id].name if r.product_id in ctx.products else
                {"sucha": "żywność sucha", "chlodzona": "żywność chłodzona", "mrozona": "żywność mrożona"}.get(
                    getattr(r.product_group, "value", ""), r.product_id or "?"))
        who = cat.recipients.get(r.recipient_id, r.recipient_id)
        picks = [p for p in plan.picks if p.request_id == r.request_id]
        times = sorted({trips[p.trip_id].depart for p in picks if p.trip_id in trips})
        head = f"• {who}, {what} ({r.request_id}: {render.num(r.qty)} {r.unit.value} na {r.due:%d.%m %H:%M})"
        if r.request_id in short:
            s = short[r.request_id]
            part = "częściowo" if picks else "nie"
            lines.append(f"{head}: {part}, brakuje {render.num(s.missing_qty)} {s.unit.value}. Powód: {s.reason_text}")
        elif picks:
            lines.append(f"{head}: tak, wyjazd {', '.join(f'{x:%H:%M}' for x in times)}.")
        else:
            lines.append(f"{head}: brak przydziału w horyzoncie planu.")
    return "\n".join(lines)


def stock_warning(args: dict) -> str:
    """Zgłoszenie większe niż cały dostępny zapas produktu: ostrzeżenie (silnik i tak pokaże brak)."""
    try:
        from foodops.engine import api
        pid = args.get("product_id")
        if not pid or not args.get("qty"):
            return ""
        inv = api.get_inventory(product_id=str(pid))
        total = sum(x.available_qty for x in inv.lots if x.lot.status == m.LotStatus.AVAILABLE)
        if float(args["qty"]) > total:
            return (f" Uwaga: to więcej niż cały dostępny zapas ({render.num(total)} {_val(args.get('unit', ''))}); "
                    "sprawdź ilość z odbiorcą.")
    except Exception:
        return ""
    return ""


def turn_text(outcomes: list[ToolOutcome], cat: Optional[guard.Catalog] = None, plan_shown: bool = False) -> str:
    """Zdania o tym, co się stało w tej turze. Plan i różnice dopisuje pętla (chat_view)."""
    cat = cat or guard.Catalog()
    lines: list[str] = []
    later_plan = {i for i, o in enumerate(outcomes)
                  if o.ok and o.name in _PLAN_TOOLS + ("get_plan",) and o.result is not None}
    for i, o in enumerate(outcomes):
        r = o.result
        if o.rejected:
            lines.append("Odrzuciłeś zapis. Niczego nie zmieniono.")
        elif o.missing_fields:
            continue  # pytanie o dane: obsługuje pętla
        elif o.validation_error:
            if not any(x.name == o.name and x.ok for x in outcomes[i + 1:]):
                lines.append(friendly_error(o.error))  # model nie poprawił argumentów: operator wie, czego brak
            continue
        elif not o.ok:
            if o.name in ("get_plan", "diff_plans") and any(j > i for j in later_plan):
                continue  # model zajrzał do zapisanego planu przed policzeniem nowego: bez znaczenia dla operatora
            lines.append(friendly_error(o.error))
        elif o.name == "record_event" and isinstance(r, m.RecordResult):
            what = f"{EVENT_PL.get(_val(o.args.get('kind')), _val(o.args.get('kind')))} {o.args.get('target_id', '')}".strip()
            if r.duplicate:
                lines.append(f"Zdarzenie już było zapisane ({r.record_id}: {what}). Nic nie zdublowano.")
            elif r.saved:
                lines.append(f"Zapisano zdarzenie {r.record_id}: {what}.")
            else:
                lines.append(f"Nie zapisano zdarzenia: {r.message}.")
        elif o.name == "record_request" and isinstance(r, m.RecordResult):
            a = o.args
            desc = (f"{_who(cat, a.get('recipient_id'))}, {render.num(float(a['qty'])) if a.get('qty') else '?'} "
                    f"{_val(a.get('unit', ''))} ({_what(cat, a)}), termin {_due(a.get('due'))}")
            if r.duplicate:
                lines.append(f"To zgłoszenie już jest zapisane ({r.record_id}). Nic nie zdublowano. Jeśli to osobne, kolejne "
                             "zgłoszenie, napisz to wprost (np. „drugie zgłoszenie”).")
            elif r.saved:
                lines.append(f"Zapisano zgłoszenie {r.record_id}: {desc}." + stock_warning(a) +
                             (f" Uwaga: {r.message.split('uwaga: ', 1)[1]}." if "uwaga: " in r.message else ""))
            else:
                lines.append(f"Nie zapisano zgłoszenia ({desc}): {r.message}. Popraw dane i napisz jeszcze raz.")
        elif o.name == "save_plan" and isinstance(r, m.SavePlanResult):
            if getattr(o, "unchanged", False):
                lines.append(f"Plan bez zmian względem v{r.version}: nie zapisuję nowej wersji.")
            elif not r.saved:
                lines.append("Planu nie zapisano, bo nie przeszedł walidacji: "
                             + "; ".join(v.message for v in r.violations) + ".")
        elif o.name == "diff_plans" and isinstance(r, m.PlanDiff) and not r.changes:
            lines.append(f"Między v{r.from_version} a v{r.to_version} nie ma różnic.")
        elif isinstance(r, m.InventoryResult):
            if not plan_shown:  # przy planie stan magazynu tylko zaśmieca odpowiedź; plan ma wszystkie liczby
                lines += guard._inventory_facts(r, cat)
        elif o.name == "search_procedures":
            lines.append(guard.procedure_answer(o))
    text = "\n".join(dict.fromkeys(x for x in lines if x))
    return text if text or plan_shown else guard.NO_DATA
