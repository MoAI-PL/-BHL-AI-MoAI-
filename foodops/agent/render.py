"""Renderer stałego formatu odpowiedzi 4.2 (MASTER_PROMPT.md). T19; używają go T10, T11, T20, T23.

Wszystkie liczby pochodzą z obiektów silnika, nigdy z tekstu modelu.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Optional

from foodops.domain import models as m


@dataclass
class RenderContext:
    """Nazwy i parametry do czytelnego raportu. Puste = pokazujemy identyfikatory."""
    products: dict[str, m.Product] = field(default_factory=dict)
    recipients: dict[str, m.Recipient] = field(default_factory=dict)
    vehicles: dict[str, m.Vehicle] = field(default_factory=dict)
    lots: dict[str, m.Lot] = field(default_factory=dict)
    requests: dict[str, m.Request] = field(default_factory=dict)
    routes_valid_as_of: Optional[date] = None
    demo: bool = True

    @classmethod
    def from_inventory(cls, inv: m.InventoryResult) -> "RenderContext":
        routes = [r.valid_as_of for r in inv.routes]
        return cls(
            products={p.product_id: p for p in inv.products},
            recipients={r.recipient_id: r for r in inv.recipients},
            vehicles={v.vehicle_id: v for v in inv.vehicles},
            lots={il.lot.lot_id: il.lot for il in inv.lots},
            requests={r.request_id: r for r in inv.requests},
            routes_valid_as_of=min(routes) if routes else None,
        )


def context_from_engine() -> RenderContext:
    """Kontekst z silnika (odczyt, bez zmian stanu). Gdy silnik niegotowy: pusty kontekst."""
    try:
        from foodops.engine import api
        return RenderContext.from_inventory(api.get_inventory())
    except Exception:
        return RenderContext()


def num(x: Optional[float]) -> str:
    if x is None:
        return "?"
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def hm(t: Optional[datetime]) -> str:
    return t.strftime("%H:%M") if t else "?"


def _unit(u: m.Unit) -> str:
    return u.value if isinstance(u, m.Unit) else str(u)


def _product_name(ctx: RenderContext, product_id: Optional[str]) -> str:
    p = ctx.products.get(product_id or "")
    return p.name if p else (product_id or "?")


def _lot_product(ctx: RenderContext, lot_id: str) -> str:
    lot = ctx.lots.get(lot_id)
    return _product_name(ctx, lot.product_id) if lot else ""


def _recipient(ctx: RenderContext, recipient_id: Optional[str]) -> str:
    r = ctx.recipients.get(recipient_id or "")
    return r.name if r else (recipient_id or "?")


def render_plan(plan: m.PlanVersion, diff: Optional[m.PlanDiff] = None, ctx: Optional[RenderContext] = None) -> str:
    ctx = ctx or RenderContext()
    L: list[str] = []
    title = f"PLAN v{plan.version}" if plan.version else "PLAN (projekt niezapisany)"
    status = "ZATWIERDZONY" if plan.status == m.PlanStatus.ZATWIERDZONY else "PROJEKT do zatwierdzenia"
    end = plan.created_at + timedelta(hours=plan.horizon_h)
    L.append(f"{title} · {status} · horyzont {num(plan.horizon_h)} h (do {hm(end)})")
    age = int((plan.created_at - plan.data_as_of).total_seconds() // 60)
    roads = f"lokalny wykaz tras ({ctx.routes_valid_as_of.isoformat()})" if ctx.routes_valid_as_of else "lokalny wykaz tras"
    L.append(f"Dane: eksport WMS {hm(plan.data_as_of)} (sprzed {age} min) · drogi: {roads}" + (" · DEMO" if ctx.demo else ""))

    trip_label = {t.trip_id: f"K{i}" for i, t in enumerate(plan.trips, 1)}
    L += ["", "KURSY"]
    for t in plan.trips:
        v = ctx.vehicles.get(t.vehicle_id)
        cool = "" if v is None else (" chłodnia" if v.refrigerated else " bez chłodzenia")
        cap = f"/{num(v.capacity_kg)}" if v and v.capacity_kg else ""
        fuel = f"/{num(v.fuel_l)}" if v and v.fuel_l is not None else ""
        L.append(f"  {trip_label[t.trip_id]}  {t.vehicle_id}{cool} · {hm(t.depart)} → {hm(t.return_)} (z powrotem) · "
                 f"{num(t.load_kg)}{cap} kg · paliwo {num(t.fuel_needed_l)}{fuel} l")
        goods = ", ".join(f"{num(x.qty)} {_unit(x.unit)} {_lot_product(ctx, x.lot_id)} ({x.lot_id}, {x.location_id})".replace("  ", " ")
                          for x in t.lines)
        L.append(f"      → {_recipient(ctx, t.recipient_id)}: {goods or '—'}")
    if not plan.trips:
        L.append("  brak kursów")

    L += ["", "LISTA KOMPLETACYJNA (wg regałów)"]
    for p in sorted(plan.picks, key=lambda x: (x.location_id, x.lot_id)):
        req = ctx.requests.get(p.request_id)
        who = _recipient(ctx, req.recipient_id) if req else p.request_id
        trip = trip_label.get(p.trip_id or "", "bez kursu")
        L.append(f"  {p.location_id}  {p.lot_id}  {_lot_product(ctx, p.lot_id) or '—'}  {num(p.qty)} {_unit(p.unit)}  → {trip} {who}")
    if not plan.picks:
        L.append("  brak pozycji")

    refs = sorted({h.procedure_ref for h in plan.holds if h.procedure_ref})
    L += ["", "WSTRZYMANE DO OCENY" + (f" (📄 {', '.join(refs)})" if refs else "")]
    for h in plan.holds:
        lot = ctx.lots.get(h.lot_id)
        where = f"  {lot.location_id}  {num(lot.qty)} {_unit(lot.unit)}" if lot else ""
        last = max(h.measurements, key=lambda r: r.ts) if h.measurements else None
        meas = f"  ostatni pomiar {num(last.temp_c)}°C ({hm(last.ts)})" if last else ""
        L.append(f"  {h.lot_id}  {_lot_product(ctx, h.lot_id)}{where}{meas}  [{h.reason_code.value}]".replace("    ", "  "))
    if not plan.holds:
        L.append("  brak")

    L += ["", "NIEZREALIZOWANE"]
    for s in plan.shortages:
        req = ctx.requests.get(s.request_id)
        who = _recipient(ctx, req.recipient_id) if req else s.request_id
        what = _product_name(ctx, req.product_id) if req and req.product_id else (req.product_group.value if req and req.product_group else "")
        L.append(f"  {who}: {num(s.missing_qty)} {_unit(s.unit)} {what} — {s.reason_text} [{s.reason_code.value}]".replace("  —", " —"))
    if not plan.shortages:
        L.append("  brak")

    held = {h.lot_id for h in plan.holds}
    excluded = [e for e in plan.exclusions if e.lot_id not in held]  # wstrzymane są już wyżej, z pomiarami (T37)
    if excluded:
        L += ["", "WYŁĄCZONE Z WYDAŃ"]
        for e in excluded:
            L.append(f"  {e.lot_id}  {_lot_product(ctx, e.lot_id)}  — {e.reason_text} [{e.reason_code.value}]")

    if diff is not None:
        L += ["", render_diff(diff, ctx)]

    if plan.unconfirmed:
        L += ["", "NIE POTWIERDZONO"]
        for u in plan.unconfirmed:
            req = ctx.requests.get(u.request_id) if u.request_id else None
            who = f"{_recipient(ctx, req.recipient_id)} ({u.request_id}): " if req else (f"{u.request_id}: " if u.request_id else "")
            L.append(f"  {who}{u.subject} Do potwierdzenia: {u.missing}. [{u.reason_code.value}]")

    if plan.violations:
        L += ["", "NARUSZENIA (tego planu nie wolno zapisać)"]
        for v in plan.violations:
            L.append(f"  [{v.invariant}] {v.message}")
    return "\n".join(L)


def render_diff(diff: m.PlanDiff, ctx: Optional[RenderContext] = None) -> str:
    """Zmiany między wersjami dla operatora (T37): najpierw przydziały z nazwami, potem braki i wstrzymania;
    kursy (numery i godziny) tylko jako liczba zmian, bo pełny opis jest w raporcie plan_v<N>.md/json."""
    ctx = ctx or RenderContext()
    L = [f"ZMIANY względem v{diff.from_version} (v{diff.to_version})"]
    groups: dict[str, list[m.Change]] = {}
    for c in diff.changes:
        groups.setdefault(c.what.split(" ", 1)[0], []).append(c)

    def who(req_id: str) -> str:
        req = ctx.requests.get(req_id)
        return f"{_recipient(ctx, req.recipient_id)} ({req_id})" if req else req_id

    for c in groups.pop("Przydział", []):
        _, req_id, lot_id = (c.what.split(" ") + ["", ""])[:3]
        product = _lot_product(ctx, lot_id)
        L.append(f"  {who(req_id)}: {product + ' ' if product else ''}z {lot_id}: {c.before or '0'} → {c.after or '0'}"
                 f" · {c.reason}")
    for c in groups.pop("Brak", []):
        req_id = c.what.split(" ", 1)[-1]
        L.append(f"  Brak u {who(req_id)}: {(c.before or 'brak').split(' · ')[0]} → {(c.after or 'pokryte').split(' · ')[0]}"
                 f" · {c.reason}")
    for c in groups.pop("Wstrzymanie", []):
        lot_id = c.what.split(" ", 1)[-1]
        state = "nowe wstrzymanie" if not c.before else ("zdjęte z planu" if not c.after else "zmiana")
        L.append(f"  Wstrzymanie {lot_id} {_lot_product(ctx, lot_id)}: {state} · {c.reason}".replace("  ·", " ·"))
    trips = groups.pop("Kurs", [])
    if trips:
        L.append(f"  Kursy: {len(trips)} zmienionych (pojazd, godziny albo ładunek; szczegóły w sekcji KURSY i w raporcie)")
    for c in (x for rest in groups.values() for x in rest):
        L.append(f"  {c.what}: {c.before or '—'} → {c.after or '—'} · {c.reason}")
    if not diff.changes:
        L.append("  brak zmian")
    return "\n".join(L)
