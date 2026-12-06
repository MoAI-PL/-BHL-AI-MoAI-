"""Plan w czacie (Air, `zapytaj`) czytelny dla pracownika magazynu: najpierw wnioski i decyzje, potem kursy.

Pełny format 4.2 (lista kompletacyjna, numery partii, kody przyczyn) zostaje w raporcie plan_v<N>.md i w CLI `plan`.
Wszystkie liczby pochodzą z obiektów silnika, nigdy z tekstu modelu.
"""
from __future__ import annotations

import re
from collections import OrderedDict, defaultdict
from datetime import timedelta
from pathlib import Path
from typing import Optional

from foodops.agent.render import RenderContext, _lot_product, _product_name, _recipient, hm, num
from foodops.domain import models as m

REASON = {
    "BRAK_ZAPASU": "za mało towaru",
    "BRAK_TRASY": "brak trasy w lokalnym wykazie",
    "BRAK_PALIWA": "za mało paliwa na kurs z powrotem i rezerwą",
    "PRZEKROCZONA_LADOWNOSC": "ładunek za ciężki dla dostępnych pojazdów",
    "BRAK_POJAZDU_CHLODZONEGO": "brak wolnego pojazdu z chłodnią",
    "BRAK_CZASU_W_HORYZONCIE": "nie zdążymy w czasie planu",
    "BRAK_PARAMETRU_POJAZDU": "brak danych pojazdu",
    "PRZETERMINOWANA": "po terminie przydatności",
    "WARUNKI_PRZECHOWYWANIA": "temperatura poza zakresem",
    "WSTRZYMANA_AWARIA": "awaria strefy",
}
GROUP = {"sucha": "żywności suchej", "chlodzona": "żywności chłodzonej", "mrozona": "żywności mrożonej"}


def _code(x) -> str:
    return getattr(x, "value", x)


def _unit(u) -> str:
    u = _code(u)
    return "porcji" if u == "porcje" else u


def _short(name: str) -> str:
    """Nazwa odbiorcy bez dopisku (DEMO), który i tak jest w nagłówku."""
    return name.replace(" (DEMO)", "")


def _what(ctx: RenderContext, req: Optional[m.Request]) -> str:
    if req is None:
        return ""
    if req.product_id:
        return _product_name(ctx, req.product_id)
    return "porcje " + GROUP.get(_code(req.product_group), _code(req.product_group) or "")


def _report_link(version: Optional[int]) -> str:
    if not version:
        return ""
    from foodops.db.connection import ROOT, setting
    directory = Path(setting("FOODOPS_REPORT_DIR", "reports") or "reports")
    path = directory / f"plan_v{version}.md"
    shown = path.as_posix() if not path.is_absolute() else (ROOT / path).as_posix()
    return f"📄 Pełny plan z listą kompletacyjną i numerami partii: [plan_v{version}.md]({shown})"


def render_plan_chat(plan: m.PlanVersion, diff: Optional[m.PlanDiff] = None,
                     ctx: Optional[RenderContext] = None) -> str:
    ctx = ctx or RenderContext()
    end = plan.created_at + timedelta(hours=plan.horizon_h)
    age = int((plan.created_at - plan.data_as_of).total_seconds() // 60)
    title = f"Plan v{plan.version}" if plan.version else "Plan (podgląd, niezapisany)"
    status = "zatwierdzony" if plan.status == m.PlanStatus.ZATWIERDZONY else "projekt do zatwierdzenia"
    L = [f"### {title} · na {num(plan.horizon_h)} h (do {hm(end)})",
         f"{status.capitalize()} · dane z eksportu {hm(plan.data_as_of)} (sprzed {age} min)" + (" · DEMO" if ctx.demo else "")]

    # ---- w skrócie
    by_recipient: "OrderedDict[str, list[m.Trip]]" = OrderedDict()
    for t in sorted(plan.trips, key=lambda t: t.depart):
        by_recipient.setdefault(t.recipient_id, []).append(t)
    refs = sorted({h.procedure_ref for h in plan.holds if h.procedure_ref})
    short = []
    if plan.trips:
        dest = ", ".join(f"{_short(_recipient(ctx, r))} ({', '.join(hm(t.depart) for t in ts)})"
                         for r, ts in by_recipient.items())
        short.append(f"- 🚚 **{len(plan.trips)} {_kursy(len(plan.trips))}:** {dest}")
    else:
        short.append("- 🚚 **Brak kursów** w tym planie")
    if plan.holds:
        zones = sorted({ctx.lots[h.lot_id].zone_id for h in plan.holds if h.lot_id in ctx.lots})
        where = f" ({', '.join(zones)})" if zones else ""
        short.append(f"- ⛔ **{len(plan.holds)} {_partie(len(plan.holds))} wstrzymanych do oceny**{where}"
                     + (f" · 📄 {', '.join(refs)}" if refs else ""))
    if plan.shortages:
        who = {ctx.requests[s.request_id].recipient_id if s.request_id in ctx.requests else s.request_id
               for s in plan.shortages}
        short.append(f"- ⚠️ **{len(who)} {'odbiorca nie dostanie' if len(who) == 1 else 'odbiorców nie dostanie'} "
                     f"wszystkiego** ({len(plan.shortages)} {_pozycje(len(plan.shortages))}, szczegóły niżej)")
    else:
        short.append("- ✅ Wszystkie zgłoszenia w horyzoncie są pokryte")
    L += ["", "**W skrócie**", *short]

    # ---- decyzje operatora
    decisions = []
    for u in plan.unconfirmed:
        req = ctx.requests.get(u.request_id or "")
        who = _short(_recipient(ctx, req.recipient_id)) if req else (u.request_id or "")
        decisions.append(f"- **{who}:** {REASON.get(_code(u.reason_code), u.subject).rstrip('.')}. "
                         f"Potrzebne: {u.missing}.")
    for v in plan.violations:
        decisions.append(f"- **Plan ma błąd ({v.invariant}):** {v.message} Tego planu nie wolno zapisać.")
    if decisions:
        L += ["", "**❓ Do Twojej decyzji**", *decisions]

    # ---- czego nie dowieziemy
    if plan.shortages:
        L += ["", "**⚠️ Czego nie dowieziemy**"]
        per: "OrderedDict[str, list]" = OrderedDict()
        for s in plan.shortages:
            req = ctx.requests.get(s.request_id)
            per.setdefault(req.recipient_id if req else s.request_id, []).append((s, req))
        for rid, items in per.items():
            parts, why = [], []
            for s, req in items:
                of = f" z {num(req.qty)}" if req and _code(req.unit) == _code(s.unit) and req.qty > s.missing_qty else ""
                parts.append(f"{_what(ctx, req) or s.request_id}: brakuje {num(s.missing_qty)}{of} {_unit(s.unit)}")
                reason = REASON.get(_code(s.reason_code), s.reason_text)
                if reason not in why:
                    why.append(reason)
            dues = sorted({hm(req.due) for _, req in items if req})
            due = f" (termin {', '.join(dues)})" if dues else ""
            L.append(f"- **{_short(_recipient(ctx, rid))}**{due}: {'; '.join(parts)} — {', '.join(why)}")

    # ---- kursy
    if plan.trips:
        L += ["", "**🚚 Kursy**", "", "| Kurs | Pojazd | Odjazd → powrót | Dokąd | Co wieziemy | Ładunek |",
              "|---|---|---|---|---|---|"]
        for i, t in enumerate(plan.trips, 1):
            v = ctx.vehicles.get(t.vehicle_id)
            kind = "" if v is None else (" (chłodnia)" if v.refrigerated else "")
            goods: "OrderedDict[tuple[str, str], float]" = OrderedDict()
            for x in t.lines:
                key = (_lot_product(ctx, x.lot_id) or x.lot_id, _unit(x.unit))
                goods[key] = goods.get(key, 0) + x.qty
            what = ", ".join(f"{name} {num(q)} {u}" for (name, u), q in goods.items()) or "—"
            cap = f" / {num(v.capacity_kg)}" if v and v.capacity_kg else ""
            L.append(f"| K{i} | {t.vehicle_id}{kind} | {hm(t.depart)} → {hm(t.return_)} | "
                     f"{_short(_recipient(ctx, t.recipient_id))} | {what} | {num(t.load_kg)}{cap} kg |")

    # ---- wstrzymane
    if plan.holds:
        L += ["", "**⛔ Wstrzymane do oceny**" + (f" · 📄 {', '.join(refs)}" if refs else "")]
        groups: "OrderedDict[tuple, list[str]]" = OrderedDict()
        for h in plan.holds:
            lot = ctx.lots.get(h.lot_id)
            last = max(h.measurements, key=lambda r: r.ts) if h.measurements else None
            key = (lot.zone_id if lot else "", _code(h.reason_code),
                   f"ostatni pomiar {num(last.temp_c)} °C o {hm(last.ts)}" if last else "")
            item = f"{_lot_product(ctx, h.lot_id) or h.lot_id}" + (f" {num(lot.qty)} {_unit(lot.unit)}" if lot else "")
            groups.setdefault(key, []).append(item)
        for (zone, code, meas), items in groups.items():
            head = f"**{zone}** ({REASON.get(code, code)}" if zone else f"({REASON.get(code, code)}"
            L.append(f"- {head}{', ' + meas if meas else ''}): {', '.join(items)}")

    # ---- wyłączone
    held = {h.lot_id for h in plan.holds}
    excluded = [e for e in plan.exclusions if e.lot_id not in held]
    if excluded:
        L += ["", "**Nie wydajemy też:** " + "; ".join(
            f"{_lot_product(ctx, e.lot_id) or e.lot_id} — {_exclusion(e)}" for e in excluded)]

    if diff is not None:
        L += ["", render_diff_chat(diff, ctx)]
    link = _report_link(plan.version)
    if link:
        L += ["", link]
    return "\n".join(L)


def _exclusion(e: m.Exclusion) -> str:
    code = _code(e.reason_code)
    if code == "BRAK_ZAPASU":
        return "całość zarezerwowana"
    return REASON.get(code, e.reason_text)


def _kursy(n: int) -> str:
    return "kurs" if n == 1 else "kursy" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "kursów"


def _pozycje(n: int) -> str:
    return "pozycja" if n == 1 else "pozycje" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "pozycji"


def _partie(n: int) -> str:
    return "partia" if n == 1 else "partie" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "partii"


_QTY = re.compile(r"^\s*(-?[\d\s]+(?:[.,]\d+)?)\s*(.*)$")


def _qty(text: Optional[str]) -> tuple[float, str]:
    mm = _QTY.match((text or "").split(" · ")[0])
    if not mm:
        return 0.0, ""
    return float(mm.group(1).replace(" ", "").replace(",", ".")), mm.group(2).strip()


def render_diff_chat(diff: m.PlanDiff, ctx: Optional[RenderContext] = None) -> str:
    """Co się zmieniło, zdaniami per odbiorca: produkt +/− albo „z innej partii”; braki i wstrzymania zbiorczo."""
    ctx = ctx or RenderContext()
    L = [f"**🔄 Co się zmieniło od v{diff.from_version}**"]
    if not diff.changes:
        return "\n".join(L + ["- nic się nie zmieniło"])
    per: "OrderedDict[str, OrderedDict[tuple[str, str], list[float]]]" = OrderedDict()
    reasons: dict[str, set[str]] = defaultdict(set)
    why: dict[str, list[str]] = defaultdict(list)
    holds, trips, other = [], 0, []
    for c in diff.changes:
        kind = c.what.split(" ", 1)[0]
        if kind == "Przydział":
            _, req_id, lot_id = (c.what.split(" ") + ["", ""])[:3]
            req = ctx.requests.get(req_id)
            who = _short(_recipient(ctx, req.recipient_id)) if req else req_id
            b, unit = _qty(c.before)
            a, unit_a = _qty(c.after)
            key = (_lot_product(ctx, lot_id) or lot_id, unit or unit_a)
            per.setdefault(who, OrderedDict()).setdefault(key, [0.0, 0.0])
            per[who][key][0] += b
            per[who][key][1] += a
            text = _named(c.reason, ctx)
            if text and text not in why[who]:
                why[who].append(text)
        elif kind == "Brak":
            req_id = c.what.split(" ", 1)[-1]
            req = ctx.requests.get(req_id)
            who = _short(_recipient(ctx, req.recipient_id)) if req else req_id
            b, unit = _qty(c.before)
            a, unit_a = _qty(c.after)
            reasons[who].add(f"brak {_what(ctx, req)}: " + (f"{num(b)} → {num(a)} {_unit(unit or unit_a)}" if b or a else "zmiana"))
            per.setdefault(who, OrderedDict())
        elif kind == "Wstrzymanie":
            holds.append(c)
        elif kind == "Kurs":
            trips += 1
        else:
            other.append(c)
    for who, products in per.items():
        parts = []
        for (name, unit), (b, a) in products.items():
            d = a - b
            if abs(d) < 1e-9:
                parts.append(f"{name} z innej partii")
            elif b == 0:
                parts.append(f"{name} +{num(d)} {_unit(unit)} (nowe)")
            elif a == 0:
                parts.append(f"{name} −{num(b)} {_unit(unit)} (już nie dostaje)")
            else:
                parts.append(f"{name} {'+' if d > 0 else '−'}{num(abs(d))} {_unit(unit)}")
        parts += sorted(reasons.get(who, ()))
        if parts:
            because = f" _(powód: {'; '.join(why[who][:2])})_" if why.get(who) else ""
            L.append(f"- **{who}:** " + "; ".join(parts) + because)
    if holds:
        new = [c for c in holds if not c.before]
        why = (new or holds)[0].reason.split(". ")[0].rstrip(".")
        L.append(f"- ⛔ {len(new) or len(holds)} {_partie(len(new) or len(holds))} "
                 f"{'nowo wstrzymanych' if new else 'ze zmienionym wstrzymaniem'} — {why}")
    if trips:
        L.append(f"- 🚚 {trips} {_kursy(trips)} z nowym pojazdem, godziną albo ładunkiem (tabela wyżej)")
    for c in other:
        L.append(f"- {c.what}: {c.before or '—'} → {c.after or '—'} ({c.reason})")
    return "\n".join(L)


_REQ_ID = re.compile(r"\b(Z-\d+|ZM-\d+)\b")


def _named(reason: str, ctx: RenderContext) -> str:
    """Powód zmiany z silnika z nazwami odbiorców zamiast numerów zgłoszeń."""
    def name(mm):
        req = ctx.requests.get(mm.group(1))
        return _short(_recipient(ctx, req.recipient_id)) if req else mm.group(1)
    text = _REQ_ID.sub(name, reason or "").strip().rstrip(".")
    return text[:1].lower() + text[1:] if text else ""
