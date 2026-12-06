"""Zapis zdarzeń i zgłoszeń odbiorców (MASTER_PROMPT 8.7, PRC-ZG-001). Właściciel: T18.

Zasady:
- ten sam `idempotency_key` => wynik pierwszego zapisu z `duplicate=True`, nic się nie dubluje (PRC-ZG-001 §4.2);
- brak pola, które zmienia wynik => `saved=False` i `missing_fields` z nazwami argumentów, bez zgadywania (§2.3);
- priorytet zgłoszenia = priorytet odbiorcy z wykazu; podnieść go można tylko z notatką, kto i dlaczego (§5.3);
- czas zdarzenia domyślnie = chwila zapisu, czyli czas planu (§2.2);
- każdy zapis (także odrzucony i powtórzony) trafia do dziennika (`logging`, logger `foodops.engine.events`).
"""
from __future__ import annotations

from datetime import datetime
import logging
from math import isfinite
from pathlib import Path
import re
import sqlite3
from typing import Callable, Optional

from pydantic import ValidationError

from foodops.db.connection import connect
from foodops.domain.models import Event, EventKind, ProductGroup, RecordResult, Request, Unit

log = logging.getLogger(__name__)

# Nazwy pól po polsku do komunikatów (agent dostaje nazwy argumentów w `missing_fields`).
_PL = {
    "kind": "rodzaj zdarzenia", "target_id": "czego dotyczy (strefa, pojazd albo trasa)", "by": "kto zgłasza",
    "ts": "czas zdarzenia", "recipient_id": "odbiorca", "product_id": "produkt",
    "product_group": "produkt albo grupa produktów", "qty": "ilość", "unit": "jednostka", "due": "termin dostawy",
    "note": "notatka", "idempotency_key": "klucz zapisu",
}

# Czego dotyczy zdarzenie danego rodzaju: (tabela, kolumna, nazwa w komunikacie).
_TARGETS = {
    EventKind.ZONE_FAILURE: ("zones", "zone_id", "strefy"),
    EventKind.VEHICLE_UNAVAILABLE: ("vehicles", "vehicle_id", "pojazdu"),
    EventKind.ROUTE_CLOSED: ("routes", "route_id", "trasy"),
}


# Jednostki liczone w całości: plan wydaje tylko całe sztuki i opakowania. Porcje mogą być ułamkowe,
# bo plan i tak zaokrągla je w górę do całych jednostek produktu (PRC-WY-001 §3.3).
_WHOLE = {Unit.SZT, Unit.OP}


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _missing(fields: list[str], extra: str = "") -> RecordResult:
    message = "brakuje: " + ", ".join(_PL.get(f, f) for f in fields)
    return RecordResult(saved=False, missing_fields=fields, message=message + (f" ({extra})" if extra else ""))


def _rejected(message: str) -> RecordResult:
    return RecordResult(saved=False, message=message)


def _enum(enum, value):
    """Wartość słownikowa albo None, gdy jej nie ma; zły tekst => ValueError z listą dozwolonych."""
    if _blank(value):
        return None
    if isinstance(value, str):
        text = value.strip()
        value = next((item for item in enum if item.value.lower() == text.lower()), text)
    try:
        return enum(value)
    except (ValueError, TypeError):
        allowed = ", ".join(item.value for item in enum)
        raise ValueError(f"nieznana wartość „{value}”; dozwolone: {allowed}") from None


def _local(value, name: str) -> datetime:
    if isinstance(value, str):  # np. z CLI: „2026-12-05T18:00” albo „2026-12-05 18:00”
        text = value.strip()
        try:
            if len(text) <= 10:  # sama data: godziny nie zgadujemy
                raise ValueError
            value = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError(f"{name}: podaj datę i godzinę, np. 2026-12-05T18:00") from None
    if not isinstance(value, datetime):
        raise ValueError(f"{name}: podaj datę i godzinę")
    if value.utcoffset() is not None:
        raise ValueError(f"{name}: podaj czas lokalny bez strefy")
    return value


def _text(value, name: str) -> Optional[str]:
    """Pole tekstowe bez spacji na brzegach albo None; inny typ => ValueError po polsku."""
    if _blank(value):
        return None
    if not isinstance(value, str):
        raise ValueError(f"{_PL.get(name, name)}: podaj tekst, a nie {value!r}")
    return value.strip()


def _find(db: sqlite3.Connection, table: str, column: str, value: str) -> Optional[str]:
    """ID z wykazu dokładnie takie jak w bazie; „r-szp” znajduje „R-SZP”, ale tylko gdy pasuje jedno."""
    found = [row[0] for row in db.execute(
        f'SELECT "{column}" FROM "{table}" WHERE "{column}" = ? COLLATE NOCASE', (value,))]
    if value in found:
        return value
    return found[0] if len(found) == 1 else None


def _known(db: sqlite3.Connection, table: str, column: str, label: str = "") -> str:
    rows = db.execute(f'SELECT "{column}"{", " + label if label else ""} FROM "{table}" ORDER BY "{column}"')
    return ", ".join(f"{r[0]} ({r[1]})" if label else r[0] for r in rows)


def _next_id(db: sqlite3.Connection, table: str, column: str, prefix: str) -> str:
    """Kolejny numer w stylu demo (E-001, Z-012), liczony od największego istniejącego."""
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    numbers = [int(match.group(1)) for (value,) in db.execute(f'SELECT "{column}" FROM "{table}"')
               if isinstance(value, str) and (match := pattern.match(value))]
    return f"{prefix}{max(numbers, default=0) + 1:03d}"


def _save(
    database: Path,
    table: str,
    id_column: str,
    prefix: str,
    key: str,
    build: Callable[[sqlite3.Connection], "RecordResult | dict"],
    what: str,
) -> RecordResult:
    """Wspólny szkielet zapisu: blokada zapisu, sprawdzenie klucza, walidacja, INSERT, wpis w dzienniku.

    `build(db)` zwraca RecordResult (odmowa, nic nie zapisujemy) albo słownik pól rekordu bez ID.
    Wszystko dzieje się w jednej transakcji BEGIN IMMEDIATE, więc dwa równoległe zapisy z tym samym
    kluczem nie utworzą dwóch rekordów, a numery ID się nie powtórzą.
    """
    if not database.is_file():
        raise FileNotFoundError(f"Brak bazy {database}. Uruchom scripts/reset_demo.py.")
    with connect(database, writable=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        try:
            existing = db.execute(
                f'SELECT "{id_column}" FROM "{table}" WHERE idempotency_key = ?', (key,)
            ).fetchone()
        except sqlite3.OperationalError as error:
            if "no such table" not in str(error):
                raise
            raise ValueError("Baza nie zawiera eksportu. Uruchom scripts/reset_demo.py.") from error
        if existing is not None:
            record_id = existing[0]
            log.info("%s %s: powtórzenie klucza %r, nic nie zapisano", what, record_id, key)
            return RecordResult(saved=True, record_id=record_id, duplicate=True,
                                message=f"{what} {record_id} było już zapisane tym kluczem; nic nie zdublowano")
        outcome = build(db)
        if isinstance(outcome, RecordResult):
            log.info("%s %s (klucz %r): %s", what, "już zapisane" if outcome.saved else "odrzucone", key,
                     outcome.message)
            return outcome
        record_id = _next_id(db, table, id_column, prefix)
        row = {id_column: record_id, **outcome, "idempotency_key": key}
        model = Event if table == "events" else Request
        try:
            row = model.model_validate(row).model_dump(mode="json", by_alias=True)
        except ValidationError as error:
            details = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'rekord'}: {e['msg']}" for e in error.errors())
            log.info("%s odrzucone (klucz %r): %s", what, key, details)
            return _rejected(f"niepoprawne dane: {details}")
        columns = ", ".join(f'"{name}"' for name in row)
        db.execute(f'INSERT INTO "{table}" ({columns}) VALUES ({", ".join("?" for _ in row)})', tuple(row.values()))
        log.info("%s %s zapisane (klucz %r): %s", what, record_id, key,
                 {k: v for k, v in row.items() if k not in (id_column, "idempotency_key")})
        return RecordResult(saved=True, record_id=record_id, message=f"{what} {record_id} zapisane")


def _key(idempotency_key) -> Optional[str]:
    return None if _blank(idempotency_key) or not isinstance(idempotency_key, str) else idempotency_key.strip()


# ------------------------------------------------------------ zdarzenia

def record_event(
    database: Path,
    plan_now: datetime,
    kind,
    target_id,
    by,
    idempotency_key,
    ts: Optional[datetime] = None,
    note: str = "",
) -> RecordResult:
    key = _key(idempotency_key)
    if key is None:
        return _missing(["idempotency_key"])
    missing = [name for name, value in (("kind", kind), ("target_id", target_id), ("by", by)) if _blank(value)]
    problem = None
    target = author = None
    try:
        kind = _enum(EventKind, kind)
        ts = None if _blank(ts) else _local(ts, "czas zdarzenia")
        target = _text(target_id, "target_id")
        author = _text(by, "by")
        note = "" if note is None else _text(note, "note") or ""
    except ValueError as error:
        problem = str(error)
    when = (ts or plan_now).replace(microsecond=0)

    def build(db):
        if missing:  # najpierw dopytujemy o brakujące pola, potem o złe wartości
            return _missing(missing)
        if problem:
            return _rejected(problem)
        table, column, label = _TARGETS[kind]
        found = _find(db, table, column, target)
        if found is None:
            return _rejected(f"nie ma {label} „{target}” w lokalnym wykazie; znane: {_known(db, table, column)}")
        # Ta sama awaria zgłoszona drugi raz innymi słowami (inny klucz) to nadal powtórzenie (PRC-ZG-001 §4.2):
        # zdarzenia nie mają „końca”, więc drugi wpis niczego nie zmienia. Wyjątek: wcześniejszy czas zdarzenia
        # to nowa informacja (plan uwzględni zdarzenie od wcześniejszej chwili), więc wtedy zapisujemy.
        for event_id, ts_text, author_before in db.execute(
                'SELECT event_id, ts, "by" FROM events WHERE kind = ? AND target_id = ? ORDER BY ts, event_id',
                (kind.value, found)):
            if datetime.fromisoformat(ts_text) <= when:
                return RecordResult(
                    saved=True, record_id=event_id, duplicate=True,
                    message=f"to zdarzenie ({kind.value}, {found}) jest już zapisane jako {event_id} "
                            f"(od {datetime.fromisoformat(ts_text):%Y-%m-%d %H:%M}, zgłosił: {author_before}); "
                            f"nic nie zdublowano")
        return {"kind": kind, "target_id": found, "ts": when, "by": author, "note": note}

    result = _save(database, "events", "event_id", "E-", key, build, "zdarzenie")
    if result.saved and not result.duplicate and when > plan_now:
        result.message += (f"; uwaga: czas zdarzenia {when:%Y-%m-%d %H:%M} jest późniejszy niż czas planu "
                           f"{plan_now:%Y-%m-%d %H:%M}, plan uwzględni je dopiero od tej chwili")
    return result


# ------------------------------------------------------------ zgłoszenia

def record_request(
    database: Path,
    plan_now: datetime,
    recipient_id,
    qty,
    unit,
    due,
    idempotency_key,
    product_id=None,
    product_group=None,
    priority=None,
    note: str = "",
) -> RecordResult:
    key = _key(idempotency_key)
    if key is None:
        return _missing(["idempotency_key"])
    missing = []
    if _blank(recipient_id):
        missing.append("recipient_id")
    if _blank(product_id) and _blank(product_group):
        missing.append("product_group")
    if _blank(qty):
        missing.append("qty")
    if _blank(unit):
        missing.append("unit")
    if _blank(due):
        missing.append("due")
    problem = None
    recipient = product = None
    text = ""
    try:
        recipient = _text(recipient_id, "recipient_id")
        product = _text(product_id, "product_id")
        text = "" if note is None else _text(note, "note") or ""
        if isinstance(qty, str) and qty.strip():  # np. z CLI: „40” albo „2,5”
            try:
                qty = float(qty.strip().replace(",", "."))
            except ValueError:
                raise ValueError("ilość musi być liczbą większą od zera") from None
        unit = _enum(Unit, unit)
        group = _enum(ProductGroup, product_group)
        due = None if _blank(due) else _local(due, "termin dostawy")
        if not _blank(qty) and (isinstance(qty, bool) or not isinstance(qty, (int, float))
                                or not isfinite(qty) or qty <= 0):
            raise ValueError("ilość musi być liczbą większą od zera")
        if unit in _WHOLE and not _blank(qty) and not float(qty).is_integer():
            # Plan wydaje całe sztuki/opakowania (PRC-WY-001 §3.3): z 2,5 op. zrobiłby fałszywy brak 0,5 op.
            raise ValueError(f"ilość w jednostce {unit.value} musi być liczbą całkowitą (podano {qty}); "
                             f"dopytaj odbiorcę, nie zaokrąglaj")
        if priority is not None and (isinstance(priority, bool) or not isinstance(priority, int) or priority < 1):
            raise ValueError("priorytet musi być liczbą całkowitą od 1 (1 = najwyższy)")
        if product is not None and group is not None:
            raise ValueError("podaj produkt ALBO grupę produktów, nie oba naraz")
    except ValueError as error:
        problem = str(error)

    def build(db):
        if missing:  # najpierw dopytujemy o brakujące pola, potem o złe wartości
            return _missing(missing)
        if problem:
            return _rejected(problem)
        found = _find(db, "recipients", "recipient_id", recipient)
        if found is None:
            return _rejected(f"nie ma odbiorcy „{recipient}” w wykazie odbiorców; znani: "
                             f"{_known(db, 'recipients', 'recipient_id', 'name')}")
        default_priority = db.execute("SELECT priority FROM recipients WHERE recipient_id = ?", (found,)).fetchone()[0]
        product_found = None
        if product is not None:
            product_found = _find(db, "products", "product_id", product)
            if product_found is None:
                return _rejected(f"nie ma produktu „{product}” w wykazie; sprawdź ID w get_inventory "
                                 f"albo podaj grupę produktów")
            info = db.execute("SELECT unit, portions_per_unit FROM products WHERE product_id = ?",
                              (product_found,)).fetchone()
            if unit == Unit.PORCJE and not info["portions_per_unit"]:
                return _rejected(f"produkt {product_found} nie ma liczby porcji w jednostce; podaj ilość w {info['unit']}")
            if unit != Unit.PORCJE and unit.value != info["unit"]:
                return _rejected(f"produkt {product_found} jest w jednostce {info['unit']}, a nie {unit.value}")
        else:
            column = "portions_per_unit IS NOT NULL AND portions_per_unit > 0" if unit == Unit.PORCJE else "unit = ?"
            params = (group.value,) if unit == Unit.PORCJE else (group.value, unit.value)
            if db.execute(f'SELECT 1 FROM products WHERE "group" = ? AND {column}', params).fetchone() is None:
                return _rejected(f"w grupie {group.value} nie ma produktów w jednostce {unit.value}")
        # To samo zgłoszenie innymi słowami (inny klucz) = powtórzenie (PRC-ZG-001 §4.2). Wyjątek: operator
        # mówi wprost, że to kolejne, osobne zgłoszenie. Zgłoszenia z eksportu WMS nie są porównywane.
        if not re.search(r"\b(drugie|kolejne|jeszcze\s+jedno|osobne|ponowne)\b", text.lower()):
            same = db.execute(
                'SELECT request_id FROM requests WHERE recipient_id = ? AND COALESCE(product_id, "") = ? '
                'AND COALESCE(product_group, "") = ? AND unit = ? AND qty = ? AND due = ? '
                'AND idempotency_key NOT LIKE "wms-%" ORDER BY request_id LIMIT 1',
                (found, product_found or "", group.value if group else "", unit.value, float(qty),
                 due.isoformat())).fetchone()
            if same is not None:
                return RecordResult(
                    saved=True, record_id=same[0], duplicate=True,
                    message=f"takie samo zgłoszenie jest już zapisane jako {same[0]}; nic nie zdublowano. "
                            f"Jeśli to osobne, kolejne zgłoszenie, napisz to wprost (np. „drugie zgłoszenie”)")
        source_note = text
        level = default_priority
        if priority is not None and priority != default_priority:
            if priority > default_priority:
                return _rejected(f"priorytetu zgłoszenia nie obniża się poniżej priorytetu odbiorcy "
                                 f"({default_priority}); PRC-ZG-001 §5.3")
            if not text:
                return _rejected("podnieść priorytet zgłoszenia można tylko na wyraźne polecenie kierownika zmiany; "
                                 "zapytaj, kto i dlaczego podnosi priorytet, i zapisz to w notatce (PRC-ZG-001 §5.3)")
            level = priority
            source_note = f"{text} [priorytet podniesiony z {default_priority} na {priority}]"
        return {
            "recipient_id": found, "product_id": product_found, "product_group": group, "qty": qty,
            "unit": unit, "priority": level, "due": due, "created_at": plan_now.replace(microsecond=0),
            "source_note": source_note,
        }

    result = _save(database, "requests", "request_id", "Z-", key, build, "zgłoszenie")
    if result.saved and not result.duplicate and due < plan_now:
        result.message += (f"; uwaga: termin dostawy {due:%Y-%m-%d %H:%M} już minął (czas planu "
                           f"{plan_now:%Y-%m-%d %H:%M}), sprawdź go z odbiorcą")
    return result
