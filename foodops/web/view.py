"""Dane dla panelu operatora (T41): to samo co w raporcie 4.2, ale jako JSON z nazwami zamiast identyfikatorów.

Wszystkie liczby pochodzą z silnika (`foodops/engine/api.py`). Strefy i zapisane zdarzenia czytamy z bazy tylko
do wyświetlenia (połączenie tylko do odczytu); nic tutaj nie zapisuje.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Optional

from foodops.agent.render import RenderContext, num
from foodops.db.connection import connect, database_path
from foodops.domain import models as m
from foodops.engine import api
from foodops.engine.versions import compare

GROUP_NAMES = {"sucha": "żywność sucha", "chlodzona": "żywność chłodzona", "mrozona": "żywność mrożona"}
REASONS = {  # kody przyczyn 8.8 prostym językiem (krótka etykieta; pełne zdanie przychodzi z silnika)
    "BRAK_ZAPASU": "za mało towaru",
    "PRZETERMINOWANA": "po terminie",
    "WSTRZYMANA_AWARIA": "wstrzymana po awarii",
    "WARUNKI_PRZECHOWYWANIA": "złe warunki przechowywania",
    "BRAK_POJAZDU_CHLODZONEGO": "brak auta z chłodnią",
    "PRZEKROCZONA_LADOWNOSC": "auto pełne",
    "BRAK_PALIWA": "za mało paliwa",
    "BRAK_CZASU_W_HORYZONCIE": "nie zdążymy w 12 h",
    "BRAK_TRASY": "brak trasy w wykazie",
    "BRAK_PARAMETRU_POJAZDU": "brak danych pojazdu",
}
EVENT_TITLES = {
    "zone_failure": "Awaria strefy {t}",
    "vehicle_unavailable": "Pojazd {t} niedostępny",
    "route_closed": "Droga zamknięta: {t}",
}


def hm(t: Optional[datetime]) -> str:
    return t.strftime("%H:%M") if t else "—"


def qty(x: float, unit: m.Unit | str) -> str:
    u = unit.value if isinstance(unit, m.Unit) else str(unit)
    if u == "porcje":  # 1 porcja, 2 porcje, 5 porcji
        whole = abs(x - round(x)) < 1e-9
        k = int(round(x))
        u = ("porcja" if k == 1 else "porcje" if k % 10 in (2, 3, 4) and k % 100 not in (12, 13, 14) else "porcji") \
            if whole else "porcji"
    return f"{num(x)} {u}"


# ------------------------------------------------------------ odczyt tylko do wyświetlenia

def _rows(sql: str, params: tuple = ()) -> list[dict]:
    with connect(database_path()) as db:
        return [dict(r) for r in db.execute(sql, params)]


def events() -> list[dict]:
    try:
        return _rows('SELECT event_id, kind, target_id, ts, "by", note FROM events ORDER BY ts, event_id')
    except Exception:
        return []


def zones() -> list[dict]:
    return _rows("SELECT zone_id, type, temp_min_c, temp_max_c, operational FROM zones ORDER BY zone_id")


def latest_plan() -> Optional[m.PlanVersion]:
    try:
        return api.get_plan()
    except ValueError:
        return None


# ------------------------------------------------------------ stan magazynu

def state() -> dict[str, Any]:
    inv = api.get_inventory(include_measurements=True)
    ev = events()
    failed = {e["target_id"]: e for e in ev if e["kind"] == "zone_failure"}
    off_vehicles = {e["target_id"]: e for e in ev if e["kind"] == "vehicle_unavailable"}
    closed_routes = {e["target_id"]: e for e in ev if e["kind"] == "route_closed"}
    last_reading: dict[str, m.TemperatureReading] = {}
    series: dict[str, list] = defaultdict(list)
    for r in sorted(inv.measurements, key=lambda r: r.ts):
        series[r.zone_id].append({"t": hm(r.ts), "v": r.temp_c, "manual": r.source != m.ReadingSource.CZUJNIK})
    for r in inv.measurements:
        if r.zone_id not in last_reading or r.ts >= last_reading[r.zone_id].ts:
            last_reading[r.zone_id] = r
    lots_in_zone = defaultdict(int)
    for il in inv.lots:
        if il.lot.status == m.LotStatus.AVAILABLE:
            lots_in_zone[il.lot.zone_id] += 1
    saved = latest_plan()
    held_by_zone = defaultdict(int)
    if saved:
        lot_zone = {il.lot.lot_id: il.lot.zone_id for il in inv.lots}
        for h in saved.holds:
            held_by_zone[lot_zone.get(h.lot_id, "?")] += 1

    zone_list = []
    for z in zones():
        r = last_reading.get(z["zone_id"])
        hi = z["temp_max_c"]
        zone_list.append({
            "id": z["zone_id"], "type": z["type"], "min": z["temp_min_c"], "max": hi,
            "temp": r.temp_c if r else None, "temp_ts": hm(r.ts) if r else None,
            "temp_src": r.source.value if r else None,
            "too_warm": bool(r and hi is not None and r.temp_c > hi),
            "failed": z["zone_id"] in failed, "since": hm(datetime.fromisoformat(failed[z["zone_id"]]["ts"]))
            if z["zone_id"] in failed else None,
            "lots": lots_in_zone[z["zone_id"]], "held": held_by_zone[z["zone_id"]],
            "cooled": z["temp_max_c"] is not None, "series": series.get(z["zone_id"], []),
        })

    recipients = {r.recipient_id: r for r in inv.recipients}
    route_of = {r.route_id: r for r in inv.recipients if r.route_id}
    alarms = []
    for zid, e in failed.items():
        zone = next((z for z in zone_list if z["id"] == zid), None)
        kind_of = {"chłodnia": "chłodni", "mroźnia": "mroźni", "magazyn suchy": "magazynu suchego"}
        alarms.append({"level": "alarm", "zone": zid,
                       "title": f"Awaria {kind_of.get(zone['type'], 'strefy') if zone else 'strefy'} {zid}",
                       "detail": f"od {hm(datetime.fromisoformat(e['ts']))} · zgłosił: {e['by']}",
                       "held": zone["held"] if zone else 0})
    for vid, e in off_vehicles.items():
        alarms.append({"level": "warn", "title": f"Pojazd {vid} niedostępny",
                       "detail": f"od {hm(datetime.fromisoformat(e['ts']))} · zgłosił: {e['by']}"})
    for rid, e in closed_routes.items():
        who = route_of.get(rid)
        alarms.append({"level": "warn", "title": f"Droga zamknięta: {who.name if who else rid}",
                       "detail": f"trasa {rid} · od {hm(datetime.fromisoformat(e['ts']))}"})

    return {
        "now": inv.plan_now.isoformat(), "now_hm": hm(inv.plan_now),
        "data_as_of": hm(inv.data_as_of),
        "data_age_min": int((inv.plan_now - inv.data_as_of).total_seconds() // 60),
        "zones": zone_list,
        "vehicles": [{
            "id": v.vehicle_id, "refrigerated": v.refrigerated, "capacity_kg": v.capacity_kg,
            "fuel_l": v.fuel_l, "fuel_reserve_l": v.fuel_reserve_l,
            "from": hm(v.available_from), "to": hm(v.available_to), "off": v.vehicle_id in off_vehicles,
        } for v in inv.vehicles],
        "routes": [{
            "id": r.route_id, "to": r.to, "to_name": recipients[r.to].name if r.to in recipients else r.to,
            "km": r.distance_km, "min": r.drive_min, "closed": r.route_id in closed_routes,
            "valid_as_of": r.valid_as_of.isoformat(),
        } for r in inv.routes],
        "recipients": [{"id": r.recipient_id, "name": r.name, "priority": r.priority, "route": r.route_id,
                        "route_closed": bool(r.route_id and r.route_id in closed_routes)}
                       for r in sorted(inv.recipients, key=lambda r: (r.priority, r.name))],
        "products": [{"id": p.product_id, "name": p.name, "group": p.group.value, "unit": p.unit.value}
                     for p in sorted(inv.products, key=lambda p: (p.group.value, p.name))],
        "alarms": alarms,
        "saved_version": saved.version if saved else None,
        "saved_at": hm(saved.created_at) if saved else None,
    }


# ------------------------------------------------------------ podgląd zdarzenia przed zapisem

def event_preview(kind: str, target: str) -> dict[str, Any]:
    """Co się stanie po zapisie zdarzenia: tylko odczyt, żeby operator wiedział, co klika."""
    if kind == "zone_failure":
        inv = api.get_inventory(zone_id=target)
        lots = [il for il in inv.lots if il.lot.status == m.LotStatus.AVAILABLE]
        names = {p.product_id: p.name for p in inv.products}
        hits = api.search_procedures("awaria chłodni wstrzymanie partii")
        ref = f"{hits[0].procedure_id} v{hits[0].version} {hits[0].section}" if hits else None
        return {"headline": f"{len(lots)} partii z {target} zostanie wstrzymanych do oceny",
                "items": [f"{names.get(il.lot.product_id, il.lot.product_id)} · {qty(il.lot.qty, il.lot.unit)} · "
                          f"{il.lot.lot_id} · {il.lot.location_id}" for il in lots],
                "source": ref, "action": f"Wstrzymaj {len(lots)} partii i przelicz plan"}
    plan = latest_plan()
    ctx = RenderContext.from_inventory(api.get_inventory())
    if kind == "vehicle_unavailable":
        trips = [t for t in (plan.trips if plan else []) if t.vehicle_id == target]
        return {"headline": f"Pojazd {target} wypada z planu" + (f" · {len(trips)} kursów do przeplanowania" if trips else ""),
                "items": [f"{hm(t.depart)}–{hm(t.return_)} → {_recipient(ctx, t.recipient_id)}" for t in trips],
                "source": None, "action": f"Wyłącz {target} i przelicz plan"}
    if kind == "route_closed":
        who = [r.name for r in ctx.recipients.values() if r.route_id == target]
        return {"headline": f"Nie dojedziemy do: {', '.join(who) or target}",
                "items": ["Zgłoszenia tego odbiorcy trafią do „nie potwierdzono” z powodem „brak trasy”."],
                "source": None, "action": "Zamknij drogę i przelicz plan"}
    raise ValueError(f"nieznany rodzaj zdarzenia: {kind}")


# ------------------------------------------------------------ plan

def _recipient(ctx: RenderContext, rid: Optional[str]) -> str:
    r = ctx.recipients.get(rid or "")
    return r.name if r else (rid or "?")


def _product(ctx: RenderContext, pid: Optional[str]) -> str:
    p = ctx.products.get(pid or "")
    return p.name if p else (pid or "?")


def _lot_product(ctx: RenderContext, lot_id: str) -> str:
    lot = ctx.lots.get(lot_id)
    return _product(ctx, lot.product_id) if lot else lot_id


def _request_label(ctx: RenderContext, req_id: str) -> tuple[str, str]:
    req = ctx.requests.get(req_id)
    if not req:
        return req_id, ""
    what = _product(ctx, req.product_id) if req.product_id else GROUP_NAMES.get(
        req.product_group.value if req.product_group else "", "")
    return _recipient(ctx, req.recipient_id), what


def plan_json(plan: m.PlanVersion, ctx: RenderContext) -> dict[str, Any]:
    labels = {t.trip_id: f"K{i}" for i, t in enumerate(plan.trips, 1)}
    trips = []
    for t in plan.trips:
        v = ctx.vehicles.get(t.vehicle_id)
        goods: dict[tuple, float] = defaultdict(float)
        for line in t.lines:
            goods[(_lot_product(ctx, line.lot_id), line.unit.value, line.lot_id, line.location_id)] += line.qty
        trips.append({
            "label": labels[t.trip_id], "vehicle": t.vehicle_id, "refrigerated": bool(v and v.refrigerated),
            "depart": hm(t.depart), "return": hm(t.return_), "recipient": _recipient(ctx, t.recipient_id),
            "depart_iso": t.depart.isoformat(), "return_iso": t.return_.isoformat(),
            "priority": ctx.recipients[t.recipient_id].priority if t.recipient_id in ctx.recipients else None,
            "load_kg": t.load_kg, "capacity_kg": v.capacity_kg if v else None,
            "fuel_needed_l": t.fuel_needed_l, "fuel_l": v.fuel_l if v else None,
            "lines": [{"product": p, "qty": qty(q, u), "lot": lot, "location": loc}
                      for (p, u, lot, loc), q in goods.items()],
        })
    picks = []
    for p in sorted(plan.picks, key=lambda x: (x.location_id, x.lot_id)):
        who, _ = _request_label(ctx, p.request_id)
        picks.append({"location": p.location_id, "lot": p.lot_id, "product": _lot_product(ctx, p.lot_id),
                      "qty": qty(p.qty, p.unit), "trip": labels.get(p.trip_id or "", "bez kursu"), "to": who})
    holds = []
    for h in plan.holds:
        lot = ctx.lots.get(h.lot_id)
        last = max(h.measurements, key=lambda r: r.ts) if h.measurements else None
        holds.append({"lot": h.lot_id, "product": _lot_product(ctx, h.lot_id),
                      "location": lot.location_id if lot else "", "qty": qty(lot.qty, lot.unit) if lot else "",
                      "measure": f"{num(last.temp_c)} °C o {hm(last.ts)} ({last.source.value})" if last else "",
                      "reason": REASONS.get(h.reason_code.value, h.reason_code.value), "code": h.reason_code.value,
                      "source": h.procedure_ref})
    shortages = []
    for s in plan.shortages:
        who, what = _request_label(ctx, s.request_id)
        req = ctx.requests.get(s.request_id)
        shortages.append({"who": who, "what": what, "qty": qty(s.missing_qty, s.unit),
                          "priority": req.priority if req else None, "due": hm(req.due) if req else "",
                          "reason": REASONS.get(s.reason_code.value, s.reason_code.value),
                          "reason_text": s.reason_text, "code": s.reason_code.value, "request": s.request_id})
    shortages.sort(key=lambda s: (s["priority"] or 9, s["who"]))
    held = {h.lot_id for h in plan.holds}
    exclusions = [{"lot": e.lot_id, "product": _lot_product(ctx, e.lot_id), "reason": REASONS.get(e.reason_code.value, ""),
                   "reason_text": e.reason_text, "code": e.reason_code.value}
                  for e in plan.exclusions if e.lot_id not in held]
    unconfirmed = []
    for u in plan.unconfirmed:
        who = _request_label(ctx, u.request_id)[0] if u.request_id else ""
        unconfirmed.append({"who": who, "subject": u.subject, "missing": u.missing,
                            "reason": REASONS.get(u.reason_code.value, u.reason_code.value)})
    end = plan.created_at + timedelta(hours=plan.horizon_h)
    refs = sorted({h.procedure_ref for h in plan.holds if h.procedure_ref})
    return {
        "version": plan.version, "draft_id": plan.draft_id, "status": plan.status.value,
        "horizon_h": num(plan.horizon_h), "until": hm(end), "created": hm(plan.created_at),
        "start_iso": plan.created_at.isoformat(), "end_iso": end.isoformat(),
        "data_as_of": hm(plan.data_as_of),
        "data_age_min": int((plan.created_at - plan.data_as_of).total_seconds() // 60),
        "routes_as_of": ctx.routes_valid_as_of.isoformat() if ctx.routes_valid_as_of else None,
        "trips": trips, "picks": picks, "holds": holds, "hold_sources": refs, "shortages": shortages,
        "exclusions": exclusions, "unconfirmed": unconfirmed,
        "violations": [v.message for v in plan.violations],
        "counts": {"trips": len(trips), "picks": len(picks), "holds": len(holds), "shortages": len(shortages),
                   "requests": len(ctx.requests),
                   "covered": len(ctx.requests) - len({s.request_id for s in plan.shortages})},
    }


def _delivered(plan: m.PlanVersion, ctx: RenderContext) -> dict[str, dict]:
    out: dict[str, dict] = defaultdict(lambda: {"goods": defaultdict(float), "lots": set(), "short": None})
    for p in plan.picks:
        out[p.request_id]["goods"][(_lot_product(ctx, p.lot_id), p.unit.value)] += p.qty
        out[p.request_id]["lots"].add(p.lot_id)
    for s in plan.shortages:
        out[s.request_id]["short"] = s
    return out


def _goods_text(goods: dict, what: str = "") -> str:
    if goods and all(p == what for p, _ in goods):  # jeden produkt ze zgłoszenia: sama ilość
        return ", ".join(qty(q, u) for (_, u), q in sorted(goods.items()))
    return ", ".join(f"{qty(q, u)} {p}" for (p, u), q in sorted(goods.items())) or "nic"


def changes_json(before: Optional[m.PlanVersion], after: m.PlanVersion, ctx: RenderContext) -> dict[str, Any]:
    """„Co się zmieniło” z punktu widzenia odbiorców: kto dostanie mniej, kto więcej i dlaczego.
    Pod spodem pełna lista zmian z silnika (versions.compare), żeby każdą liczbę dało się sprawdzić."""
    if before is None:
        return {"from": None, "items": [], "engine": [], "new_holds": 0}
    a, b = _delivered(before, ctx), _delivered(after, ctx)
    hold_reason = {h.lot_id: h for h in after.holds}
    shifts: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for sign, plan in ((-1, before), (1, after)):
        for line in plan.picks:
            shifts[line.lot_id][line.request_id] += sign * line.qty
    excl = {e.lot_id: e.reason_text for e in after.exclusions}
    items = []
    for req_id in sorted(a.keys() | b.keys()):
        x, y = a.get(req_id), b.get(req_id)
        gx, gy = (x or {}).get("goods", {}), (y or {}).get("goods", {})
        sx, sy = (x or {}).get("short"), (y or {}).get("short")
        lots_x, lots_y = (x or {}).get("lots", set()), (y or {}).get("lots", set())
        if dict(gx) == dict(gy) and (sx and sx.missing_qty) == (sy and sy.missing_qty) and lots_x == lots_y:
            continue
        who, what = _request_label(ctx, req_id)
        miss_x = sx.missing_qty if sx else 0
        miss_y = sy.missing_qty if sy else 0
        if not gx and not sx:
            kind = "new"
        elif miss_y > miss_x:
            kind = "worse"
        elif miss_y < miss_x:
            kind = "better"
        else:
            kind = "moved"
        gone = sorted(lots_x - lots_y)
        reason = ""
        for lot in gone:
            if lot in hold_reason:
                h = hold_reason[lot]
                lot_obj = ctx.lots.get(lot)
                reason = f"partia {lot} wstrzymana ({lot_obj.zone_id if lot_obj else ''} — awaria)"
                break
            if lot in excl:
                reason = f"partia {lot}: {excl[lot]}"
                break
        if not reason:  # towar przeszedł do innego zgłoszenia (np. wyższy priorytet)
            takers = sorted({other for lot in lots_x for other, d in shifts[lot].items()
                             if other != req_id and d > 0 and shifts[lot][req_id] < 0})
            if takers:
                names = []
                for other in takers:
                    o = ctx.requests.get(other)
                    label = _recipient(ctx, o.recipient_id) if o else other
                    if o:
                        label += f" (priorytet {o.priority})"
                    if label not in names:
                        names.append(label)
                reason = "część towaru przeszła do: " + ", ".join(names)
        if not reason and kind == "new":
            reason = "nowe zgłoszenie"
        if not reason and sy:
            reason = sy.reason_text
        if not reason and kind == "moved":
            reason = "inne partie albo kurs po przeliczeniu"
        if not reason:
            reason = "zgłoszenie pokryte w nowym planie" if kind == "better" else "przeliczony przydział"
        items.append({
            "who": who, "what": what, "kind": kind, "request": req_id,
            "before": _goods_text(gx, what), "after": _goods_text(gy, what),
            "short_before": qty(miss_x, sx.unit) if sx else None, "short_after": qty(miss_y, sy.unit) if sy else None,
            "reason": reason, "lots_out": gone, "lots_in": sorted(lots_y - lots_x),
            "priority": ctx.requests[req_id].priority if req_id in ctx.requests else 9,
        })
    order = {"worse": 0, "new": 1, "better": 2, "moved": 3}
    items.sort(key=lambda i: (order[i["kind"]], i["priority"], i["who"]))
    diff = compare(before, after.model_copy(update={"version": (before.version or 0) + 1}))
    new_holds = len({h.lot_id for h in after.holds} - {h.lot_id for h in before.holds})
    return {"from": before.version, "items": items, "new_holds": new_holds,
            "engine": [{"what": c.what, "before": c.before, "after": c.after, "reason": c.reason} for c in diff.changes]}
