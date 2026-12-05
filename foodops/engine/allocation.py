"""Deterministyczny przydział zapasów do zgłoszeń i kursów."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from hashlib import sha256
from math import ceil, floor, isfinite

from foodops.db.connection import connect, database_path, setting
from foodops.domain import models as m
from foodops.engine.availability import evaluate_availability, warehouse_settings
from foodops.engine.transport import Fleet, TransportProblem, amount


def _rows(db, table, model):
    return [model.model_validate(dict(row)) for row in db.execute(f'SELECT * FROM "{table}" ORDER BY rowid')]


def build_plan(horizon_h, now):
    if not isfinite(horizon_h) or horizon_h <= 0:
        raise ValueError("Horyzont musi być dodatnią, skończoną liczbą godzin.")
    unload = float(setting("FOODOPS_UNLOAD_MIN", "20"))
    if not isfinite(unload) or unload < 0:
        raise ValueError("Czas rozładunku musi być nieujemny.")
    with connect(database_path()) as db:
        db.execute("BEGIN")
        meta = db.execute("SELECT export_ts FROM export_meta WHERE id=1").fetchone()
        if meta is None:
            raise ValueError("Brak eksportu magazynu.")
        procedure, depot = warehouse_settings(db)
        products = {p.product_id: p for p in _rows(db, "products", m.Product)}
        zones = {z.zone_id: z for z in _rows(db, "zones", m.Zone)}
        recipients = {r.recipient_id: r for r in _rows(db, "recipients", m.Recipient)}
        routes = {r.route_id: r for r in _rows(db, "routes", m.Route)}
        events = [e for e in _rows(db, "events", m.Event) if e.ts <= now]
        vehicles = _rows(db, "vehicles", m.Vehicle)
        requests = _rows(db, "requests", m.Request)
        reserved = defaultdict(float)
        for row in _rows(db, "reservations", m.Reservation):
            reserved[row.lot_id] += row.qty
        lots = [m.InventoryLot(lot=l, reserved_qty=reserved[l.lot_id], available_qty=max(0, l.qty-reserved[l.lot_id]))
                for l in _rows(db, "lots", m.Lot)]
        inventory = m.InventoryResult(lots=lots, measurements=_rows(db, "temperatures", m.TemperatureReading),
                                      data_as_of=meta["export_ts"], plan_now=now)
    availability = evaluate_availability(inventory, products, zones, events, procedure=procedure)
    stock = {row.lot.lot_id: amount(row.available_qty) for row in availability.eligible}
    blocked = {(e.kind, e.target_id) for e in events}
    fleet = Fleet([v for v in vehicles if ("vehicle_unavailable", v.vehicle_id) not in blocked],
                  now, now + timedelta(hours=horizon_h), unload)
    plan = m.PlanVersion(created_at=now, data_as_of=inventory.data_as_of, horizon_h=horizon_h,
                         holds=availability.holds, exclusions=availability.exclusions)
    for req in sorted(requests, key=lambda r: (r.priority, r.due, r.created_at, r.request_id)):
        if req.created_at > now:
            continue
        remaining = amount(req.qty)
        route = routes.get(recipients[req.recipient_id].route_id)
        problem = TransportProblem(m.ReasonCode.BRAK_ZAPASU, "Za mało dostępnego towaru w wymaganej jednostce.")
        if (route is None or route.from_ != depot or route.to != req.recipient_id
                or ("route_closed", route.route_id) in blocked):
            problem = TransportProblem(m.ReasonCode.BRAK_TRASY, "Brak dostępnej trasy w lokalnym wykazie.", "dostępna trasa")
        else:
            for row in availability.eligible:
                lot = row.lot
                product = products[lot.product_id]
                if req.product_id and req.product_id != product.product_id or req.product_group and req.product_group != product.group:
                    continue
                portions = req.unit == m.Unit.PORCJE
                if portions and not product.portions_per_unit or not portions and req.unit != lot.unit:
                    continue
                factor = amount(product.portions_per_unit) if portions else Decimal(1)
                whole = portions or lot.unit in (m.Unit.SZT, m.Unit.OP)
                while remaining > 0 and stock[lot.lot_id] > 0:
                    desired = Decimal(ceil(remaining / factor)) if portions else remaining
                    qty = min(desired, stock[lot.lot_id])
                    if whole:
                        qty = Decimal(floor(qty))
                    if qty <= 0:
                        break
                    try:
                        trip, capacity = fleet.choose(req, route, product, lot, whole)
                    except TransportProblem as error:
                        problem = error
                        break
                    qty = min(qty, capacity)
                    line = m.AllocationLine(request_id=req.request_id, lot_id=lot.lot_id, location_id=lot.location_id,
                                            qty=float(qty), unit=lot.unit, trip_id=trip.trip_id)
                    plan.picks.append(line)
                    trip.lines.append(line)
                    trip.load_kg = float(amount(trip.load_kg) + qty * amount(product.unit_mass_kg))
                    stock[lot.lot_id] -= qty
                    remaining -= qty * factor
                if remaining <= 0:
                    break
        if remaining > 0:
            plan.shortages.append(m.Shortage(request_id=req.request_id, missing_qty=float(remaining), unit=req.unit,
                                             reason_code=problem.code, reason_text=problem.message))
            if problem.missing:
                plan.unconfirmed.append(m.Unconfirmed(subject=problem.message, missing=problem.missing,
                                                      reason_code=problem.code, request_id=req.request_id))
    plan.trips = fleet.trips
    plan.draft_id = sha256(plan.model_dump_json().encode()).hexdigest()
    return plan
