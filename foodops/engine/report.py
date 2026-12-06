"""Eksport zapisanej wersji planu w formacie operatora i JSON."""
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import BaseModel

from foodops.agent.render import RenderContext, render_plan
from foodops.db.connection import ROOT, setting
from foodops.domain import models as m


class PlanReport(BaseModel):
    plan: m.PlanVersion
    diff: m.PlanDiff | None = None
    routes: list[m.Route] = []


def write_report(db, plan: m.PlanVersion, diff: m.PlanDiff | None) -> None:
    if plan.version is None or plan.version < 1:
        raise ValueError("Raport wymaga zapisanej wersji planu.")

    def index(table, key, model):
        return {row[key]: model.model_validate(dict(row)) for row in db.execute(f'SELECT * FROM "{table}"')}

    recipients = index("recipients", "recipient_id", m.Recipient)
    routes = index("routes", "route_id", m.Route)
    used = {recipients[trip.recipient_id].route_id for trip in plan.trips}
    report = PlanReport(plan=plan, diff=diff, routes=[route for key, route in sorted(routes.items()) if key in used])
    ctx = RenderContext(
        products=index("products", "product_id", m.Product),
        recipients=recipients,
        vehicles=index("vehicles", "vehicle_id", m.Vehicle),
        lots=index("lots", "lot_id", m.Lot),
        requests=index("requests", "request_id", m.Request),
        routes_valid_as_of=min((r.valid_as_of for r in report.routes), default=None),
    )
    lines = render_plan(plan, diff=diff, ctx=ctx).splitlines()
    markdown = ["# " + lines[0], "", lines[1], "",
                f"Czas eksportu WMS: {plan.data_as_of:%Y-%m-%d %H:%M}",
                f"Czas planu: {plan.created_at:%Y-%m-%d %H:%M}"]
    for line in lines[2:]:
        if line.startswith("  "):
            markdown.append(("  " if line.startswith("      ") else "- ") + line.strip())
        elif line:
            markdown.append("## " + line)
        else:
            markdown.append("")
    markdown.extend(["", "## Źródło tras"])
    if not report.routes:
        markdown.append("Lokalny wykaz tras. Brak tras wykorzystanych w kursach.")
    for route in report.routes:
        markdown.append(f"- {route.route_id} · {route.from_} → {route.to} · {route.source} · stan na {route.valid_as_of}")
    if any(hold.measurements for hold in plan.holds):
        markdown.extend(["", "## Pomiary wstrzymanych partii"])
        for hold in plan.holds:
            if hold.measurements:
                markdown.append(f"- {hold.lot_id} · {hold.procedure_ref or 'do oceny'}")
                for reading in sorted(hold.measurements, key=lambda reading: reading.ts):
                    markdown.append(f"  - {reading.zone_id} · {reading.ts:%Y-%m-%d %H:%M} · "
                                    f"{reading.temp_c:g} °C · {reading.source.value}")

    configured = setting("FOODOPS_REPORT_DIR", "")
    if configured:
        directory = ROOT / Path(configured)
    else:
        from foodops.db.connection import database_path
        db_path = database_path().resolve()
        default_db = (ROOT / "var" / "foodops.db").resolve()
        directory = ROOT / "reports" if db_path == default_db else db_path.parent / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    name = f"plan_v{plan.version}"
    destinations = {
        directory / f"{name}.md": "\n".join(markdown) + "\n",
        directory / f"{name}.json": report.model_dump_json(indent=2, by_alias=True) + "\n",
    }
    # Przy błędzie publikacji drugiego pliku odtwórz poprzedni komplet.
    with TemporaryDirectory(prefix=f".{name}-", dir=directory) as temp:
        staging = Path(temp)
        for dest, content in destinations.items():
            (staging / dest.name).write_text(content, encoding="utf-8")
            if dest.exists():
                (staging / (dest.name + ".previous")).write_bytes(dest.read_bytes())
        published = []
        try:
            for dest in destinations:
                (staging / dest.name).replace(dest)
                published.append(dest)
        except OSError:
            for dest in published:
                previous = staging / (dest.name + ".previous")
                if previous.exists():
                    previous.replace(dest)
                else:
                    dest.unlink()
            raise
