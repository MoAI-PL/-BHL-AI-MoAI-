"""Interfejs terminalowy Offline FoodOps."""
import argparse
from datetime import datetime
import math
import sqlite3
import sys
from pathlib import Path
from uuid import uuid4

from foodops.data_import.loader import reset_demo
from foodops.db.connection import ROOT, database_path, setting
from foodops.domain.models import EventKind, ProductGroup, Unit
from foodops.engine import api


def _positive(value):
    try:
        number = float(value.replace(",", "."))
    except ValueError:
        number = 0
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("podaj dodatnią, skończoną liczbę")
    return number


def _deadline(value):
    try:
        result = datetime.fromisoformat(value)
        if len(value) > 10 and result.tzinfo is None:
            return result
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("podaj lokalną datę i godzinę, np. 2026-12-05T16:30")


def _version(value):
    digits = value.removeprefix("v")
    if not digits.isascii() or not digits.isdecimal() or int(digits) < 1:
        raise argparse.ArgumentTypeError("podaj numer wersji, np. v2")
    return int(digits)


def _record(result):
    if result.message:
        print(result.message)
    if result.missing_fields:
        print("Brakuje: " + ", ".join(result.missing_fields), file=sys.stderr)
    if result.record_id and not result.message:
        label = "Już zapisano" if result.duplicate else "Zapisano"
        print(f"{label}: {result.record_id}")
    return 0 if (result.saved or result.duplicate) and not result.missing_fields else 1


def _inventory(args):
    result = api.get_inventory(args.produkt, args.strefa, args.pomiary)
    print(f"Dane z {result.data_as_of:%Y-%m-%d %H:%M} · czas planu {result.plan_now:%Y-%m-%d %H:%M}")
    if not result.lots:
        print("Brak pasujących partii.")
    for row in result.lots:
        lot = row.lot
        print(f"{lot.lot_id} · {lot.product_id} · {lot.location_id} · stan {lot.qty:g} {lot.unit.value} · "
              f"rezerwacje {row.reserved_qty:g} · wolne po rezerwacjach {row.available_qty:g} · {lot.status.value}")
    for reading in result.measurements:
        print(f"{reading.zone_id} · {reading.ts:%Y-%m-%d %H:%M} · {reading.temp_c:g} °C · {reading.source.value}")
    return 0


def _plan(args):
    from foodops.agent.render import context_from_engine, render_plan

    horizon = args.horyzont if args.horyzont is not None else _positive(setting("FOODOPS_HORIZON_H", "12"))
    draft = api.compute_plan(horizon)
    if not args.zapisz:
        print(render_plan(draft, ctx=context_from_engine()))
        return 0
    result = api.save_plan(draft)
    if not result.saved:
        for violation in result.violations:
            print(violation.message, file=sys.stderr)
        print("Plan nie został zapisany.", file=sys.stderr)
        return 1
    print(render_plan(draft.model_copy(update={"version": result.version}), result.diff, context_from_engine()))
    return 0


def _content_key(*parts) -> str:
    """Klucz z treści zapisu: to samo polecenie wpisane drugi raz niczego nie dubluje (8.7)."""
    import hashlib
    raw = "|".join(str(getattr(p, "value", p)).strip().lower() for p in parts)
    return "cli-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _dispatch(args):
    command = args.command
    if command == "reset":
        db = database_path()
        source = Path(args.source) if args.source else ROOT / "data/demo"
        reset_demo(source, db)
        print(f"Wczytano dane DEMO z {source} do {db}")
    elif command == "stan":
        return _inventory(args)
    elif command == "awaria":
        key = args.klucz or _content_key("awaria", args.strefa)
        return _record(api.record_event(EventKind.ZONE_FAILURE, args.strefa, args.operator, key))
    elif command == "zgloszenie":
        try:
            target = {"product_group": ProductGroup(args.produkt)}
        except ValueError:
            target = {"product_id": args.produkt}
        key = args.klucz or _content_key("zgloszenie", args.odbiorca, args.ilosc, args.jednostka, args.produkt,
                                         args.termin)
        return _record(api.record_request(args.odbiorca, args.ilosc, args.jednostka, args.termin, key, **target))
    elif command == "plan":
        return _plan(args)
    elif command == "wersje":
        latest = api.get_plan()
        if latest is None or latest.version is None:
            print("Brak zapisanych wersji.")
        else:
            for number in range(1, latest.version + 1):
                version = latest if number == latest.version else api.get_plan(number)
                print(f"v{version.version} · {version.created_at:%Y-%m-%d %H:%M} · {version.status.value}")
    elif command == "roznice":
        from foodops.agent.render import context_from_engine, render_diff
        print(render_diff(api.diff_plans(args.od, args.do), context_from_engine()))
    elif command == "procedura":
        hits = api.search_procedures(" ".join(args.zapytanie))
        if not hits:
            print("Brak pasujących procedur.")
        for hit in hits:
            print(f"{hit.procedure_id} v{hit.version} · {hit.section} · {hit.path}:{hit.line}\n{hit.text}")
    elif command == "zapytaj":
        from foodops.agent.loop import run
        answer = run(" ".join(args.polecenie))
        print(answer.text)
        return int(answer.stop_reason in {"llm_error", "bad_args", "max_steps"})
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    reset = commands.add_parser("reset", help="zastąp lokalne dane eksportem DEMO")
    reset.add_argument("--source", help="folder eksportu magazynu (domyślnie data/demo); może mieć mapowanie.yaml")
    inventory = commands.add_parser("stan", help="pokaż stan i rezerwacje")
    inventory.add_argument("--produkt")
    inventory.add_argument("--strefa")
    inventory.add_argument("--pomiary", action="store_true")
    failure = commands.add_parser("awaria", help="zgłoś awarię strefy")
    failure.add_argument("strefa")
    failure.add_argument("--operator", default="operator CLI")
    failure.add_argument("--klucz", help="klucz do bezpiecznego ponowienia zapisu")
    request = commands.add_parser("zgloszenie", help="zapisz zgłoszenie odbiorcy")
    request.add_argument("odbiorca")
    request.add_argument("ilosc", type=_positive)
    request.add_argument("jednostka", type=Unit, choices=[u.value for u in Unit])
    request.add_argument("produkt", metavar="GRUPA_LUB_PRODUKT")
    request.add_argument("termin", type=_deadline)
    request.add_argument("--klucz", help="klucz do bezpiecznego ponowienia zapisu")
    plan = commands.add_parser("plan", help="oblicz projekt dostaw")
    plan.add_argument("--horyzont", type=_positive)
    plan.add_argument("--zapisz", action="store_true", help="zapisz jako nową wersję")
    commands.add_parser("wersje", help="pokaż zapisane wersje")
    differences = commands.add_parser("roznice", help="porównaj dwie wersje")
    differences.add_argument("od", type=_version)
    differences.add_argument("do", type=_version)
    commands.add_parser("procedura", help="wyszukaj w procedurach").add_argument("zapytanie", nargs="+")
    commands.add_parser("zapytaj", help="uruchom lokalnego agenta").add_argument("polecenie", nargs="+")
    args = parser.parse_args(argv)
    try:
        return _dispatch(args)
    except api.NotImplementedYet as error:
        print(f"Polecenie jeszcze niedostępne ({error.task}): {error.func}.", file=sys.stderr)
    except (OSError, sqlite3.Error, ValueError, argparse.ArgumentTypeError) as error:
        print(f"Błąd: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
