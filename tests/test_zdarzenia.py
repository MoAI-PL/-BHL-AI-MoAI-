"""T18: zapis zdarzeń i zgłoszeń (MASTER_PROMPT 8.7, PRC-ZG-001)."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import logging
import sqlite3
import threading

import pytest

from foodops.data_import.loader import reset_demo
from foodops.db.connection import ROOT
from foodops.domain.models import EventKind, ProductGroup, Unit
from foodops.engine import api

NOW = datetime(2026, 12, 5, 14, 32)
DUE = datetime(2026, 12, 5, 18, 0)


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "foodops.db"
    monkeypatch.setenv("FOODOPS_DB", str(path))
    monkeypatch.setenv("FOODOPS_NOW", NOW.isoformat())
    reset_demo(ROOT / "data" / "demo", path)
    return path


def rows(path, sql, params=()):
    with closing(sqlite3.connect(path)) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, params)]


def request(**overrides):
    args = dict(recipient_id="R-SZP", qty=40, unit=Unit.OP, due=DUE, idempotency_key="tel-szpital-1",
                product_id="P-JOG-400", note="telefon od kierowniczki kuchni")
    args.update(overrides)
    return api.record_request(**args)


# ------------------------------------------------------------ zdarzenia

def test_awaria_ch02_zapisana_z_czasem_i_autorem(db):
    ts = datetime(2026, 12, 5, 14, 10)
    res = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "kierownik zmiany", "awaria-ch02", ts=ts,
                           note="agregat nie działa")
    assert res.saved and not res.duplicate and res.record_id == "E-001" and not res.missing_fields
    [row] = rows(db, "SELECT * FROM events")
    assert row == {"event_id": "E-001", "kind": "zone_failure", "target_id": "CH-02", "ts": "2026-12-05T14:10:00",
                   "by": "kierownik zmiany", "note": "agregat nie działa", "idempotency_key": "awaria-ch02"}


def test_czas_zdarzenia_domyslnie_chwila_zapisu(db):
    res = api.record_event("vehicle_unavailable", "V1", "dyspozytor", "v1-awaria")
    assert res.saved
    assert rows(db, "SELECT ts FROM events")[0]["ts"] == NOW.isoformat()


def test_podwojny_zapis_zdarzenia_to_jeden_rekord(db):
    first = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
    second = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
    assert second.saved and second.duplicate and second.record_id == first.record_id
    assert len(rows(db, "SELECT * FROM events")) == 1
    third = api.record_event(EventKind.ZONE_FAILURE, "CH-01", "operator", "k2")
    assert third.record_id == "E-002"


def test_powtorzenie_klucza_zwraca_pierwszy_wynik_nawet_z_inna_trescia(db):
    first = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
    again = api.record_event(EventKind.ZONE_FAILURE, "CH-01", "ktoś inny", "k1")
    assert again.duplicate and again.record_id == first.record_id
    assert rows(db, "SELECT target_id FROM events") == [{"target_id": "CH-02"}]


@pytest.mark.parametrize("kind,target,by,missing", [
    (None, "CH-02", "operator", ["kind"]),
    (EventKind.ZONE_FAILURE, None, "operator", ["target_id"]),
    (EventKind.ZONE_FAILURE, "  ", "operator", ["target_id"]),
    (EventKind.ZONE_FAILURE, "CH-02", "", ["by"]),
    (None, None, None, ["kind", "target_id", "by"]),
])
def test_zdarzenie_bez_wymaganych_pol_nie_jest_zapisane(db, kind, target, by, missing):
    res = api.record_event(kind, target, by, "k-brak")
    assert not res.saved and res.missing_fields == missing and res.message.startswith("brakuje: ")
    assert rows(db, "SELECT * FROM events") == []


def test_zdarzenie_dla_nieznanego_obiektu_podaje_znane(db):
    # Odmowa z listą znanych (bez missing_fields): agent poprawia ID zamiast pytać „brakuje: czego dotyczy”.
    res = api.record_event(EventKind.ZONE_FAILURE, "CH-99", "operator", "k1")
    assert not res.saved and not res.missing_fields and "CH-99" in res.message and "CH-02" in res.message
    res = api.record_event(EventKind.ROUTE_CLOSED, "CH-02", "operator", "k2")  # strefa to nie trasa
    assert not res.saved and "RT-SZP" in res.message
    assert api.record_event(EventKind.ROUTE_CLOSED, "RT-SZP", "operator", "k3").saved


def test_zdarzenie_ze_zlym_rodzajem_albo_czasem_ze_strefa(db):
    res = api.record_event("pożar", "CH-02", "operator", "k1")
    assert not res.saved and "zone_failure" in res.message
    res = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k2",
                           ts=datetime(2026, 12, 5, 14, 0, tzinfo=timezone.utc))
    assert not res.saved and "bez strefy" in res.message
    assert rows(db, "SELECT * FROM events") == []


def test_odrzucony_zapis_nie_blokuje_klucza(db):
    assert not api.record_event(EventKind.ZONE_FAILURE, None, "operator", "k1").saved
    res = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
    assert res.saved and not res.duplicate


def test_bez_klucza_nic_nie_zapisuje(db):
    res = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "  ")
    assert not res.saved and res.missing_fields == ["idempotency_key"]


def test_awaria_zapisana_przez_t18_zmienia_plan(db):
    """Kryterium odbioru 3: plan → awaria CH-02 → przeliczenie: partie z CH-02 znikają z wydań."""
    ch02 = {r["lot_id"] for r in rows(db, "SELECT l.lot_id FROM lots l JOIN locations c "
                                          "ON c.location_id = l.location_id WHERE c.zone_id = 'CH-02'")}
    assert ch02
    before = api.compute_plan()
    assert not {h.lot_id for h in before.holds} & ch02
    api.record_event(EventKind.ZONE_FAILURE, "ch-02", "operator", "k1")
    after = api.compute_plan()
    assert ch02 <= {h.lot_id for h in after.holds}
    assert not {p.lot_id for p in after.picks} & ch02


def test_zamknieta_trasa_i_pojazd_zmieniaja_plan(db):
    api.record_event(EventKind.ROUTE_CLOSED, "rt-szp", "dyspozytor", "k1")  # mała litera => ID z wykazu
    plan = api.compute_plan()
    szp = {r["request_id"] for r in rows(db, "SELECT request_id FROM requests WHERE recipient_id = 'R-SZP'")}
    assert szp and all(s.reason_code == "BRAK_TRASY" for s in plan.shortages if s.request_id in szp)
    assert not {p.request_id for p in plan.picks} & szp
    api.record_event(EventKind.VEHICLE_UNAVAILABLE, "V1", "dyspozytor", "k2")
    assert all(t.vehicle_id != "V1" for t in api.compute_plan().trips)


def test_nowe_zgloszenie_trafia_do_planu(db):
    res = request(recipient_id="R-DPS", qty=2, idempotency_key="k-plan")
    plan = api.compute_plan()
    assert sum(p.qty for p in plan.picks if p.request_id == res.record_id) +         sum(s.missing_qty for s in plan.shortages if s.request_id == res.record_id) == 2


def test_ulamek_sztuki_odrzucony_porcji_nie(db):
    res = request(qty=2.5, idempotency_key="k-ulamek")
    assert not res.saved and "całkowitą" in res.message
    assert request(qty=3.0, idempotency_key="k-calosc").saved
    res = request(product_id=None, product_group=ProductGroup.SUCHA, qty=2.5, unit=Unit.PORCJE,
                  idempotency_key="k-porcje-ulamek")
    assert res.saved
    plan = api.compute_plan()
    assert not [s for s in plan.shortages if s.request_id == res.record_id and s.missing_qty < 1]


# ------------------------------------------------------------ zgłoszenia

def test_zgloszenie_zapisane_z_priorytetem_odbiorcy(db):
    before = len(rows(db, "SELECT * FROM requests"))
    res = request(recipient_id="R-DPS")
    assert res.saved and res.record_id == f"Z-{before + 1:03d}"
    [row] = rows(db, "SELECT * FROM requests WHERE request_id = ?", (res.record_id,))
    assert row["priority"] == 2 and row["created_at"] == NOW.isoformat() and row["due"] == DUE.isoformat()
    assert row["unit"] == "op." and row["product_group"] is None and row["qty"] == 40
    assert row["source_note"] == "telefon od kierowniczki kuchni"


def test_podwojny_zapis_zgloszenia_to_jeden_rekord(db):
    before = len(rows(db, "SELECT * FROM requests"))
    first, second = request(), request()
    assert first.saved and not first.duplicate
    assert second.saved and second.duplicate and second.record_id == first.record_id
    assert len(rows(db, "SELECT * FROM requests")) == before + 1


def test_brak_terminu_odpowiedz_brakuje_termin(db):
    before = rows(db, "SELECT * FROM requests")
    res = request(due=None)
    assert not res.saved and res.missing_fields == ["due"] and res.message == "brakuje: termin dostawy"
    assert rows(db, "SELECT * FROM requests") == before


def test_brak_wielu_pol_wymienia_wszystkie(db):
    res = api.record_request(None, None, None, None, "k1")
    assert res.missing_fields == ["recipient_id", "product_group", "qty", "unit", "due"]


def test_brakujace_pola_maja_pierwszenstwo_przed_zlymi_wartosciami(db):
    res = request(due=None, unit="skrzynki")
    assert res.missing_fields == ["due"]


def test_zgloszenie_w_porcjach_z_grupy(db):
    res = request(product_id=None, product_group=ProductGroup.SUCHA, qty=80, unit=Unit.PORCJE,
                  idempotency_key="k-porcje")
    assert res.saved
    [row] = rows(db, "SELECT * FROM requests WHERE request_id = ?", (res.record_id,))
    assert row["product_group"] == "sucha" and row["product_id"] is None and row["unit"] == "porcje"


def test_wartosci_tekstowe_od_agenta(db):
    res = request(unit="op.", product_id=None, product_group="chlodzona", idempotency_key="k-tekst")
    assert res.saved


@pytest.mark.parametrize("overrides,fragment", [
    (dict(product_group=ProductGroup.SUCHA), "ALBO"),
    (dict(qty=0), "większą od zera"),
    (dict(qty=-5), "większą od zera"),
    (dict(qty=float("nan")), "większą od zera"),
    (dict(unit="skrzynki"), "dozwolone"),
    (dict(unit=Unit.KG), "jednostce op."),
    (dict(product_id="P-MAS-200", unit=Unit.PORCJE), "porcji"),
    (dict(product_id=None, product_group=ProductGroup.MROZONA, unit=Unit.L), "w grupie mrozona"),
    (dict(due=DUE.replace(tzinfo=timezone(timedelta(hours=1)))), "bez strefy"),
    (dict(priority=0), "priorytet"),
    (dict(priority=3, recipient_id="R-DPS"), "nie obniża"),
])
def test_zgloszenie_ze_zla_wartoscia_odrzucone(db, overrides, fragment):
    before = rows(db, "SELECT * FROM requests")
    res = request(**overrides)
    assert not res.saved and fragment in res.message, res.message
    assert rows(db, "SELECT * FROM requests") == before


def test_nieznany_odbiorca_albo_produkt(db):
    res = request(recipient_id="szpital")
    assert not res.saved and not res.missing_fields and "R-SZP (Szpital Miejski" in res.message
    res = request(product_id="P-NIE")
    assert not res.saved and not res.missing_fields and "P-NIE" in res.message


def test_podniesienie_priorytetu_tylko_z_notatka(db):
    res = request(recipient_id="R-SKL", priority=1, note="")
    assert not res.saved and not res.missing_fields and "kierownika zmiany" in res.message
    assert "PRC-ZG-001 §5.3" in res.message
    res = request(recipient_id="R-SKL", priority=1, note="polecenie kierownika zmiany J. Nowak: brak wody",
                  idempotency_key="k-pilne")
    assert res.saved
    [row] = rows(db, "SELECT * FROM requests WHERE request_id = ?", (res.record_id,))
    assert row["priority"] == 1 and "podniesiony z 4 na 1" in row["source_note"]
    assert "J. Nowak" in row["source_note"]


def test_priorytet_rowny_odbiorcy_nie_wymaga_notatki(db):
    res = request(priority=1, note="")
    assert res.saved
    assert rows(db, "SELECT priority, source_note FROM requests WHERE request_id = ?",
                (res.record_id,)) == [{"priority": 1, "source_note": ""}]


def test_brak_bazy(tmp_path, monkeypatch):
    monkeypatch.setenv("FOODOPS_DB", str(tmp_path / "nie_ma.db"))
    with pytest.raises(FileNotFoundError):
        api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
    assert not (tmp_path / "nie_ma.db").exists()


def test_kazdy_zapis_w_dzienniku(db, caplog):
    with caplog.at_level(logging.INFO, logger="foodops.engine.events"):
        api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
        api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
        request(due=None)
    text = caplog.text
    assert "E-001 zapisane" in text and "powtórzenie klucza" in text and "odrzucone" in text


def test_rownolegle_zapisy_z_tym_samym_kluczem(db):
    results = []

    def worker():
        results.append(api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "wspolny"))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(rows(db, "SELECT * FROM events")) == 1
    assert sum(not r.duplicate for r in results) == 1 and {r.record_id for r in results} == {"E-001"}


def test_reset_demo_czysci_zapisane_zdarzenia(db):
    api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
    reset_demo(ROOT / "data" / "demo", db)
    assert rows(db, "SELECT * FROM events") == []


def test_daty_jako_tekst(db):
    res = request(due="2026-12-05T18:00", idempotency_key="k-tekst-data")
    assert res.saved
    assert rows(db, "SELECT due FROM requests WHERE request_id = ?", (res.record_id,)) == [{"due": "2026-12-05T18:00:00"}]
    assert request(due="2026-12-05", idempotency_key="k-sama-data").message.startswith("termin dostawy: podaj datę i godzinę")
    assert request(due="jutro", idempotency_key="k-zla-data").saved is False
    assert request(due="", idempotency_key="k-pusta").missing_fields == ["due"]
    assert api.record_event("zone_failure", "CH-02", "operator", "k-ts", ts="2026-12-05 14:05").saved
    assert rows(db, "SELECT ts FROM events") == [{"ts": "2026-12-05T14:05:00"}]


def test_powtorzenie_klucza_ze_zla_wartoscia_zwraca_pierwszy_wynik(db):
    first = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")
    again = api.record_event("pożar", "CH-02", "operator", "k1")
    assert again.duplicate and again.record_id == first.record_id
    first = request()
    assert request(unit="skrzynki").record_id == first.record_id


def test_ostrzezenie_o_czasie_zdarzenia_po_czasie_planu(db):
    res = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1", ts=datetime(2026, 12, 5, 15, 0))
    assert res.saved and "późniejszy niż czas planu" in res.message
    assert "uwaga" not in api.record_event(EventKind.ZONE_FAILURE, "CH-01", "operator", "k2").message


def test_ostrzezenie_o_minionym_terminie(db):
    res = request(due=datetime(2026, 12, 5, 9, 0), idempotency_key="k-stary")
    assert res.saved and "już minął" in res.message
    assert "uwaga" not in request().message


def test_baza_bez_tabel(tmp_path, monkeypatch):
    path = tmp_path / "pusta.db"
    sqlite3.connect(path).close()
    monkeypatch.setenv("FOODOPS_DB", str(path))
    with pytest.raises(ValueError, match="reset_demo"):
        api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")


def test_wielkosc_liter_w_id_i_slownikach(db):
    res = api.record_event("ZONE_FAILURE", "ch-02", "operator", "k1")
    assert res.saved and rows(db, "SELECT kind, target_id FROM events") == [{"kind": "zone_failure", "target_id": "CH-02"}]
    res = request(recipient_id="r-szp", product_id="p-jog-400", unit="OP.", idempotency_key="k-male")
    assert res.saved
    assert rows(db, "SELECT recipient_id, product_id, unit FROM requests WHERE request_id = ?", (res.record_id,)) == [
        {"recipient_id": "R-SZP", "product_id": "P-JOG-400", "unit": "op."}]
    res = request(product_id=None, product_group="SUCHA", unit="PORCJE", idempotency_key="k-duze")
    assert res.saved


@pytest.mark.parametrize("overrides", [
    dict(product_id=5), dict(note=5), dict(recipient_id=7), dict(unit=["op."]), dict(qty="dużo"),
])
def test_zle_typy_nie_wywracaja_zgloszenia(db, overrides):
    res = request(**overrides)
    assert not res.saved and res.message and "Input should" not in res.message


@pytest.mark.parametrize("args", [
    (["x"], "CH-02", "operator"), ("zone_failure", 2, "operator"), ("zone_failure", "CH-02", 5),
])
def test_zle_typy_nie_wywracaja_zdarzenia(db, args):
    res = api.record_event(*args, "k1")
    assert not res.saved and res.message and "Input should" not in res.message


def test_ilosc_jako_tekst(db):
    res = request(qty="2,5", unit=Unit.L, product_id="P-MLE-2", idempotency_key="k-ilosc")
    assert res.saved
    assert rows(db, "SELECT qty FROM requests WHERE request_id = ?", (res.record_id,)) == [{"qty": 2.5}]


# ------------------------------------------------------------ razem z pętlą agenta (T19)

class Scripted:
    """Atrapa modelu: kolejne odpowiedzi; odpowiedź-funkcja dostaje historię rozmowy."""
    model = "atrapa"

    def __init__(self, *replies):
        self.replies = list(replies)

    def chat(self, messages, tools):
        reply = self.replies.pop(0)
        return reply(messages) if callable(reply) else reply


def call(name, **args):
    from foodops.llm.client import LLMReply, ToolCallRequest
    return LLMReply(tool_calls=[ToolCallRequest(name, args)])


def say(text):
    from foodops.llm.client import LLMReply
    return LLMReply(content=text)


def test_agent_dwa_razy_to_samo_polecenie_jeden_zapis(db):
    from foodops.agent import loop
    prompt = "Awaria chłodni CH-02, zgłasza kierownik zmiany."
    for _ in range(2):
        llm = Scripted(call("record_event", kind="zone_failure", target_id="CH-02", by="kierownik zmiany"),
                       say("Zapisano awarię."))
        loop.run(prompt, llm=llm)
    assert len(rows(db, "SELECT * FROM events")) == 1


def test_agent_brak_terminu_pyta_o_termin(db):
    from foodops.agent import loop
    llm = Scripted(call("record_request", recipient_id="R-SZP", product_id="P-JOG-400", qty=40, unit="op."),
                   say("Zapisano."))
    before = rows(db, "SELECT * FROM requests")
    res = loop.run("Szpital prosi o 40 op. jogurtu.", llm=llm)
    assert res.stop_reason == "missing_fields" and "termin dostawy" in res.text
    assert rows(db, "SELECT * FROM requests") == before


def test_agent_poprawia_nieznanego_odbiorce(db):
    """Odmowa z listą znanych odbiorców pozwala modelowi poprawić ID bez pytania operatora."""
    from foodops.agent import loop
    args = dict(product_id="P-JOG-400", qty=40, unit="op.", due="2026-12-05T18:00")
    llm = Scripted(call("record_request", recipient_id="szpital", **args),
                   lambda messages: call("record_request", recipient_id="R-SZP", **args)
                   if "R-SZP (Szpital" in messages[-1]["content"] else say("nie wiem"),
                   say("Zapisano zgłoszenie."))
    res = loop.run("Szpital prosi o 40 op. jogurtu na 18:00, 5 grudnia.", llm=llm)
    assert res.stop_reason == "end_turn" and len(res.saved) == 1
    assert rows(db, "SELECT recipient_id FROM requests WHERE request_id = 'Z-012'") == [{"recipient_id": "R-SZP"}]



def test_ta_sama_awaria_innym_kluczem_nie_dubluje(db):
    first = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "telefon-1", ts=datetime(2026, 12, 5, 14, 0))
    again = api.record_event(EventKind.ZONE_FAILURE, "ch-02", "kierownik", "telefon-2")
    assert again.saved and again.duplicate and again.record_id == first.record_id
    assert "E-001" in again.message and "operator" in again.message
    assert len(rows(db, "SELECT * FROM events")) == 1
    # inny obiekt albo inny rodzaj to osobne zdarzenia
    assert not api.record_event(EventKind.ZONE_FAILURE, "CH-01", "operator", "telefon-3").duplicate
    assert not api.record_event(EventKind.VEHICLE_UNAVAILABLE, "V1", "operator", "telefon-4").duplicate


def test_wczesniejszy_czas_tej_samej_awarii_jest_zapisany(db):
    api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k1")  # 14:32 (czas planu)
    earlier = api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "k2", ts=datetime(2026, 12, 5, 13, 0))
    assert earlier.saved and not earlier.duplicate
    assert len(rows(db, "SELECT * FROM events")) == 2
