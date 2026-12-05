"""Niezależna kontrola całego projektu względem jednej migawki SQLite."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from math import isclose, isfinite

from foodops.db.connection import setting
from foodops.domain import models as m
from foodops.engine.availability import evaluate_availability, warehouse_settings


def _index(db, table, model, key):
    return {row[key]: model.model_validate(dict(row)) for row in db.execute(f'SELECT * FROM "{table}"')}


def validate_plan(plan, db, as_of):
    issues = []

    def fail(rule, message, *refs):
        issues.append(m.Violation(invariant=rule, message=message, refs=list(refs)))

    products = _index(db, "products", m.Product, "product_id")
    zones = _index(db, "zones", m.Zone, "zone_id")
    lots = _index(db, "lots", m.Lot, "lot_id")
    vehicles = _index(db, "vehicles", m.Vehicle, "vehicle_id")
    requests = _index(db, "requests", m.Request, "request_id")
    recipients = _index(db, "recipients", m.Recipient, "recipient_id")
    routes = _index(db, "routes", m.Route, "route_id")
    events = [m.Event.model_validate(dict(row)) for row in db.execute("SELECT * FROM events")]
    blocked = {(e.kind, e.target_id) for e in events if e.ts <= as_of}
    reserved = dict(db.execute("SELECT lot_id, sum(qty) FROM reservations GROUP BY lot_id"))
    exported = datetime.fromisoformat(db.execute("SELECT export_ts FROM export_meta WHERE id=1").fetchone()[0])
    procedure, depot = warehouse_settings(db)
    if exported != plan.data_as_of:
        fail(4, "Projekt pochodzi z innego eksportu magazynu.")
    inventory = m.InventoryResult(plan_now=as_of, data_as_of=exported,
        lots=[m.InventoryLot(lot=lot, reserved_qty=reserved.get(key, 0), available_qty=lot.qty-reserved.get(key, 0))
              for key, lot in lots.items()],
        measurements=[m.TemperatureReading.model_validate(dict(r)) for r in db.execute("SELECT * FROM temperatures")])
    eligible = {x.lot.lot_id: x.available_qty for x in evaluate_availability(inventory, products, zones, events, procedure=procedure).eligible}
    assigned = defaultdict(float)
    timeline = defaultdict(list)
    fuel = defaultdict(float)
    seen = set()
    lines = []
    end = plan.created_at + timedelta(hours=plan.horizon_h)
    unload = timedelta(minutes=float(setting("FOODOPS_UNLOAD_MIN", "20")))
    for trip in plan.trips:
        tid = trip.trip_id
        if tid in seen:
            fail(2, "Powtórzony identyfikator kursu.", tid)
        seen.add(tid)
        timeline[trip.vehicle_id].append(trip)
        vehicle = vehicles.get(trip.vehicle_id)
        recipient = recipients.get(trip.recipient_id)
        route = routes.get(recipient.route_id) if recipient else None
        mass = 0.0
        delivery = None
        if not vehicle or not route or route.from_ != depot or route.to != trip.recipient_id or (
            "route_closed", route.route_id) in blocked or ("vehicle_unavailable", trip.vehicle_id) in blocked:
            fail(3, "Brak dostępnego pojazdu lub potwierdzonej trasy.", tid)
        else:
            drive = timedelta(minutes=route.drive_min)
            delivery = trip.depart + drive + unload
            if (trip.depart < max(plan.created_at, vehicle.available_from) or trip.return_ < delivery + drive
                    or trip.return_ > min(end, vehicle.available_to)):
                fail(3, "Czas kursu nie obejmuje wykonalnej dostawy i powrotu.", tid)
            if None in (vehicle.fuel_l, vehicle.fuel_reserve_l, vehicle.consumption_l_per_100km):
                fail(3, "Brak parametrów paliwa.", tid)
            else:
                required = 2 * route.distance_km * vehicle.consumption_l_per_100km / 100
                fuel[vehicle.vehicle_id] += required
                if not isclose(trip.fuel_needed_l, required) or fuel[vehicle.vehicle_id] > vehicle.fuel_l - vehicle.fuel_reserve_l + 1e-9:
                    fail(3, "Niepoprawne paliwo kursu lub naruszona rezerwa.", tid)
        if not trip.lines:
            fail(3, "Kurs nie ma ładunku.", tid)
        for line in trip.lines:
            lines.append(line)
            lot = lots.get(line.lot_id)
            req = requests.get(line.request_id)
            if not lot or not req or line.trip_id != tid or req.recipient_id != trip.recipient_id:
                fail(3, "Pozycja nie odpowiada kursowi, partii lub odbiorcy.", tid, line.request_id)
                continue
            product = products[lot.product_id]
            if (line.location_id != lot.location_id or line.unit != lot.unit or not isfinite(line.qty) or line.qty <= 0
                    or (req.product_id and req.product_id != product.product_id)
                    or (req.product_group and req.product_group != product.group)
                    or (req.unit != m.Unit.PORCJE and req.unit != lot.unit)
                    or (req.unit == m.Unit.PORCJE and not product.portions_per_unit)
                    or ((req.unit == m.Unit.PORCJE or lot.unit in (m.Unit.OP, m.Unit.SZT)) and not float(line.qty).is_integer())
                    or (delivery and (lot.best_before < delivery.date() or req.due < delivery))
                    or (product.transport_requirement != "ambient" and vehicle and not vehicle.refrigerated)):
                fail(3, "Ładunek nie spełnia warunków zgłoszenia, terminu lub przewozu.", tid, lot.lot_id)
            mass += line.qty * product.unit_mass_kg
            assigned[lot.lot_id] += line.qty
        if not isclose(mass, trip.load_kg, abs_tol=1e-9) or not vehicle or vehicle.capacity_kg is None or mass > vehicle.capacity_kg + 1e-9:
            fail(3, "Masa ładunku jest błędna lub przekracza ładowność.", tid)
    for trips in timeline.values():
        trips.sort(key=lambda t: t.depart)
        for first, second in zip(trips, trips[1:]):
            if first.return_ > second.depart:
                fail(2, "Kursy pojazdu nakładają się.", first.trip_id, second.trip_id)
    if Counter(x.model_dump_json() for x in lines) != Counter(x.model_dump_json() for x in plan.picks):
        fail(1, "Lista kompletacyjna nie odpowiada pozycjom kursów.")
    for key, qty in assigned.items():
        if key not in eligible or qty > eligible[key] + 1e-9:
            fail(4, "Przydział przekracza dostępny zapas partii.", key)
    return issues
