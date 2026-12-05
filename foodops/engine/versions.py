"""Trwałe wersje projektów i porównanie ich zapisanej treści."""
from collections import defaultdict

from foodops.db.connection import connect, database_path
from foodops.domain import models as m
from foodops.engine.report import write_report
from foodops.engine.validate import validate_plan


def _entries(plan):
    result = {}
    picks = defaultdict(float)
    for p in plan.picks:
        picks[p.request_id, p.lot_id, p.unit.value] += p.qty
    for (req, lot, unit), qty in picks.items():
        result["Przydział", req, lot] = f"{qty:g} {unit}"
    for trip in plan.trips:
        cargo = ", ".join(f"{line.request_id}/{line.lot_id} {line.qty:g} {line.unit.value}"
                          for line in sorted(trip.lines, key=lambda x: (x.request_id, x.lot_id)))
        result["Kurs", trip.trip_id] = (f"{trip.vehicle_id} → {trip.recipient_id}, {trip.depart} – {trip.return_}, "
                                        f"{trip.load_kg:g} kg, {trip.fuel_needed_l:g} l · {cargo}")
    for s in plan.shortages:
        result["Brak", s.request_id] = f"{s.missing_qty:g} {s.unit.value} · {s.reason_text}"
    for h in plan.holds:
        readings = ", ".join(f"{r.ts} {r.temp_c:g} °C ({r.source.value})" for r in h.measurements)
        result["Wstrzymanie", h.lot_id] = f"{h.reason_code.value} · {h.procedure_ref or 'do oceny'} · {readings}"
    return result


def compare(before, after):
    left, right = _entries(before), _entries(after)
    shifts = defaultdict(lambda: defaultdict(float))
    for sign, plan in ((-1, before), (1, after)):
        for line in plan.picks:
            shifts[line.lot_id][line.request_id] += sign * line.qty
    exclusions = {e.lot_id: e.reason_text for e in after.exclusions}
    shortages = {s.request_id: s.reason_text for s in after.shortages}
    changes = []
    for key in sorted(left.keys() | right.keys()):
        old, new = left.get(key), right.get(key)
        if old == new:
            continue
        category, ref, *lot = key
        if category == "Przydział":
            moves = shifts[lot[0]]
            other = sorted(request for request, delta in moves.items() if delta * moves[ref] < 0)
            reason = exclusions.get(lot[0])
            if not reason and other:
                reason = "Zmiana podziału tej partii między zgłoszenia: " + ", ".join(sorted([ref, *other])) + "."
            reason = reason or shortages.get(ref) or f"Przeliczono przydział dla {ref} według dostępności i kolejności zgłoszeń."
        elif category == "Wstrzymanie":
            reason = exclusions.get(ref, "Zmiana statusu partii w planie.")
        elif category == "Brak":
            reason = shortages.get(ref, "Zgłoszenie pokryte w nowym planie.")
        else:
            reason = "Zmieniła się obsada, czas lub ładunek kursu w przeliczonym planie."
        changes.append(m.Change(what=" ".join(key), before=old, after=new, reason=reason))
    return m.PlanDiff(from_version=before.version, to_version=after.version, changes=changes)


def _read(db, version=None):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan_versions'").fetchone():
        raise ValueError("Brak zapisanych wersji planu.")
    row = (db.execute("SELECT payload FROM plan_versions ORDER BY version DESC LIMIT 1").fetchone()
           if version is None else db.execute("SELECT payload FROM plan_versions WHERE version=?", (version,)).fetchone())
    if not row:
        raise ValueError("Brak zapisanych wersji planu." if version is None else f"Nie znaleziono planu v{version}.")
    return m.PlanVersion.model_validate_json(row[0])


def get_plan(version=None):
    with connect(database_path()) as db:
        return _read(db, version)


def diff_plans(first, second):
    with connect(database_path()) as db:
        db.execute("BEGIN")
        return compare(_read(db, first), _read(db, second))


def save_plan(plan, as_of):
    with connect(database_path(), writable=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        issues = list(plan.violations)
        for issue in validate_plan(plan, db, max(plan.created_at, as_of)):
            if issue not in issues:
                issues.append(issue)
        if issues:
            return m.SavePlanResult(saved=False, violations=issues)
        db.execute("CREATE TABLE IF NOT EXISTS plan_versions (version INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        previous = db.execute("SELECT max(version) FROM plan_versions").fetchone()[0]
        version = (previous or 0) + 1
        snapshot = plan.model_copy(update={"version": version})
        diff = compare(_read(db, previous), snapshot) if previous else None
        db.execute("INSERT INTO plan_versions VALUES (?, ?)", (version, snapshot.model_dump_json()))
        write_report(db, snapshot, diff)
        return m.SavePlanResult(saved=True, version=version, diff=diff)
