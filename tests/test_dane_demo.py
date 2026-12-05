"""T05: dane demo (data/demo/) są zgodne z kontraktem i zawierają każdy przypadek ze scenariusza.

Test czyta pliki prostym czytnikiem (csv + yaml) i waliduje je modelami z foodops.domain.models.
Nie zastępuje loadera z T13: sprawdza same dane, żeby błąd w danych wyszedł od razu.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

from foodops.domain.models import (
    Location, Lot, Product, ProductGroup, Recipient, Request, Reservation, Route,
    TemperatureReading, TransportRequirement, Unit, Vehicle, Zone,
)

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo"


def _csv(name: str) -> list[dict]:
    with open(DEMO / name, encoding="utf-8", newline="") as f:
        # pusta komórka = brak wartości (None), jak w eksporcie WMS
        return [{k: (v if v != "" else None) for k, v in row.items()} for row in csv.DictReader(f)]


def _yaml(name: str):
    with open(DEMO / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _load(model, rows, name):
    out = []
    for n, row in enumerate(rows, start=2 if name.endswith(".csv") else 1):
        try:
            out.append(model.model_validate(row))
        except Exception as e:  # czytelny błąd: plik i wiersz
            pytest.fail(f"{name}, wiersz {n}: {e}")
    return out


@pytest.fixture(scope="module")
def d():
    meta = _yaml("meta.yaml")
    return {
        "meta": meta,
        "products": {p.product_id: p for p in _load(Product, _csv("products.csv"), "products.csv")},
        "zones": {z.zone_id: z for z in _load(Zone, _csv("zones.csv"), "zones.csv")},
        "locations": {x.location_id: x for x in _load(Location, _csv("locations.csv"), "locations.csv")},
        "lots": {x.lot_id: x for x in _load(Lot, _csv("lots.csv"), "lots.csv")},
        "reservations": _load(Reservation, _csv("reservations.csv"), "reservations.csv"),
        "temps": _load(TemperatureReading, _csv("temperatures.csv"), "temperatures.csv"),
        "recipients": {r.recipient_id: r for r in _load(Recipient, _yaml("recipients.yaml"), "recipients.yaml")},
        "requests": _load(Request, _yaml("requests.yaml"), "requests.yaml"),
        "vehicles": {v.vehicle_id: v for v in _load(Vehicle, _yaml("vehicles.yaml"), "vehicles.yaml")},
        "routes": {r.route_id: r for r in _load(Route, _csv("routes.csv"), "routes.csv")},
    }


def _plan_now() -> datetime:
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.startswith("FOODOPS_NOW="):
            return datetime.fromisoformat(line.split("=", 1)[1].strip())
    raise AssertionError("brak FOODOPS_NOW w .env.example")


def _available(d, lot_id):
    reserved = sum(r.qty for r in d["reservations"] if r.lot_id == lot_id)
    return d["lots"][lot_id].qty - reserved


# ---------------------------------------------------------------- format i spójność

def test_meta_oznaczone_demo(d):
    assert d["meta"]["demo"] is True
    assert "DEMO" in d["meta"]["warehouse"]
    assert isinstance(d["meta"]["export_ts"], datetime)


def test_czas_planu_47_min_po_eksporcie(d):
    assert _plan_now() - d["meta"]["export_ts"] == timedelta(minutes=47)


def test_okolo_30_produktow_w_trzech_grupach(d):
    assert 28 <= len(d["products"]) <= 32
    assert {p.group for p in d["products"].values()} == set(ProductGroup)


def test_partie_wskazuja_istniejace_produkty_i_lokalizacje(d):
    for lot in d["lots"].values():
        assert lot.product_id in d["products"], lot.lot_id
        loc = d["locations"].get(lot.location_id)
        assert loc is not None, lot.lot_id
        assert loc.zone_id == lot.zone_id, f"{lot.lot_id}: strefa partii ≠ strefa lokalizacji"
        assert lot.unit == d["products"][lot.product_id].unit, f"{lot.lot_id}: inna jednostka niż produkt"
    for loc in d["locations"].values():
        assert loc.zone_id in d["zones"]


def test_produkty_chlodzone_i_mrozone_leza_w_chlodniach(d):
    for lot in d["lots"].values():
        req = d["products"][lot.product_id].transport_requirement
        if req is TransportRequirement.CHILLED:
            assert lot.zone_id.startswith("CH-"), lot.lot_id
        elif req is TransportRequirement.FROZEN:
            assert lot.zone_id.startswith("MR-"), lot.lot_id


def test_rezerwacje_nie_przekraczaja_stanu(d):
    for r in d["reservations"]:
        assert r.lot_id in d["lots"]
        if r.for_recipient_id:
            assert r.for_recipient_id in d["recipients"]
    for lot_id in d["lots"]:
        assert _available(d, lot_id) >= 0, lot_id


def test_zgloszenia_spojne_z_odbiorcami_i_produktami(d):
    ids = [r.request_id for r in d["requests"]]
    keys = [r.idempotency_key for r in d["requests"]]
    assert len(ids) == len(set(ids)) and len(keys) == len(set(keys))
    for r in d["requests"]:
        rec = d["recipients"].get(r.recipient_id)
        assert rec is not None, r.request_id
        assert r.priority == rec.priority, f"{r.request_id}: priorytet ≠ priorytet odbiorcy (założenie 7)"
        if r.product_id:
            assert r.product_id in d["products"], r.request_id
            assert r.unit == d["products"][r.product_id].unit, r.request_id
        else:
            assert r.unit is Unit.PORCJE, r.request_id


def test_pomiary_przed_eksportem(d):
    export = d["meta"]["export_ts"]
    for t in d["temps"]:
        assert t.zone_id in d["zones"]
        assert t.ts <= export


def test_trasy_odbiorcow(d):
    for rec in d["recipients"].values():
        if rec.route_id:
            route = d["routes"][rec.route_id]
            assert route.to == rec.recipient_id
            assert route.source == "lokalny wykaz"


# ---------------------------------------------------------------- przypadki ze scenariusza (MASTER_PROMPT T05, 3.4)

def test_partie_w_ch02_ktore_wstrzyma_awaria(d):
    ch02 = [lot for lot in d["lots"].values() if lot.zone_id == "CH-02"]
    assert len(ch02) >= 3
    ser = d["lots"]["L-SER-0207"]
    assert (ser.zone_id, ser.location_id, ser.qty) == ("CH-02", "CH-02/R01", 24)


def test_ch02_temperatura_rosnie_ale_eksport_jeszcze_w_zakresie(d):
    """Awaria agregatu ok. 12:50: temperatura rośnie, ale ostatni pomiar przed eksportem mieści się w zakresie.
    Partie z CH-02 są więc w planie bazowym, a znikają dopiero po zgłoszeniu awarii (kryterium odbioru 3)."""
    ch02 = sorted((t for t in d["temps"] if t.zone_id == "CH-02"), key=lambda t: t.ts)
    vals = [t.temp_c for t in ch02]
    assert vals == sorted(vals) and vals[-1] > vals[0]
    zone = d["zones"]["CH-02"]
    assert zone.temp_min_c <= vals[-1] <= zone.temp_max_c
    assert zone.operational is True
    assert {t.source.value for t in ch02} == {"czujnik", "pomiar ręczny"}


def test_jedna_partia_przeterminowana(d):
    today = _plan_now().date()
    expired = [lot.lot_id for lot in d["lots"].values() if lot.best_before < today]
    assert expired == ["L-KRY-0101"]


def test_brak_zapasu_mleka_po_rezerwacjach(d):
    """DPS chce 30 l mleka 2%; poza CH-02 całe mleko jest zarezerwowane (BRAK_ZAPASU)."""
    poza_ch02 = sum(_available(d, lid) for lid, lot in d["lots"].items()
                    if lot.product_id == "P-MLE-2" and lot.zone_id != "CH-02")
    assert poza_ch02 == 0
    assert any(r.product_id == "P-MLE-2" and r.recipient_id == "R-DPS" for r in d["requests"])


def test_pieciu_odbiorcow_z_priorytetami(d):
    recs = d["recipients"]
    assert len(recs) == 5
    assert recs["R-SZP"].priority == 1
    assert min(r.priority for r in recs.values()) == 1


def test_remis_priorytetow_rozstrzyga_termin(d):
    by_prio: dict[int, set] = {}
    for r in d["recipients"].values():
        by_prio.setdefault(r.priority, set()).add(r.recipient_id)
    assert any(len(v) > 1 for v in by_prio.values())


def test_jedna_trasa_celowo_brakujaca(d):
    bez_trasy = [r.recipient_id for r in d["recipients"].values() if r.route_id is None]
    assert bez_trasy == ["R-SZK"]
    assert all(r.to != "R-SZK" for r in d["routes"].values())


def test_dwa_pojazdy_jeden_chlodzony(d):
    vs = d["vehicles"]
    assert len(vs) == 2
    assert sorted(v.refrigerated for v in vs.values()) == [False, True]
    for v in vs.values():
        assert v.capacity_kg and v.fuel_l and v.consumption_l_per_100km and v.fuel_reserve_l is not None


def test_za_ciezki_ladunek_wody_dla_banku(d):
    """150 zgrzewek wody (1380 kg) nie mieści się w jednym kursie żadnego pojazdu (PRZEKROCZONA_LADOWNOSC / podział)."""
    woda = next(r for r in d["requests"] if r.product_id == "P-WOD-6X15")
    kg = woda.qty * d["products"]["P-WOD-6X15"].unit_mass_kg
    assert kg > max(v.capacity_kg for v in d["vehicles"].values())


def test_brak_paliwa_na_daleki_kurs_chlodni(d):
    """V1 (jedyny chłodzony) nie ma paliwa na kursy do szpitala, DPS i sklepu z rezerwą (BRAK_PALIWA)."""
    v1 = d["vehicles"]["V1"]
    usable = v1.fuel_l - v1.fuel_reserve_l
    need = sum(2 * d["routes"][rt].distance_km * v1.consumption_l_per_100km / 100
               for rt in ("RT-SZP", "RT-DPS", "RT-SKL"))
    assert need > usable
    sklep = d["routes"]["RT-SKL"]
    assert 2 * sklep.distance_km * v1.consumption_l_per_100km / 100 <= usable  # sam kurs do sklepu by się zmieścił


def test_porcje_suche_starczaja_przed_zgloszeniem_szpitala_a_po_nim_nie(d):
    """Polecenie 2: szpital +80 porcji suchych. Przed nim zapas porcji suchych pokrywa zgłoszenia grupowe,
    po nim już nie, więc zmienia się przydział odbiorcy o niższym priorytecie."""
    today = _plan_now().date()
    supply = 0.0
    for lot_id, lot in d["lots"].items():
        p = d["products"][lot.product_id]
        if p.group is ProductGroup.SUCHA and p.portions_per_unit and lot.best_before >= today:
            supply += _available(d, lot_id) * p.portions_per_unit
    wanted = sum(r.qty for r in d["requests"] if r.product_group is ProductGroup.SUCHA)
    assert wanted <= supply < wanted + 80


def test_fefo_jogurt_z_ch02_ma_krotszy_termin(d):
    """Plan bazowy bierze jogurt z CH-02 (FEFO); po awarii przydział przechodzi na L-JOG-0412 z CH-01/R03."""
    a, b = d["lots"]["L-JOG-0405"], d["lots"]["L-JOG-0412"]
    assert a.zone_id == "CH-02" and b.location_id == "CH-01/R03"
    assert a.best_before < b.best_before
    req = next(r for r in d["requests"] if r.product_id == "P-JOG-400")
    assert req.qty <= _available(d, "L-JOG-0412")


def test_kursy_mieszcza_sie_w_horyzoncie(d):
    now = _plan_now()
    for v in d["vehicles"].values():
        assert v.available_to > now
    for r in d["requests"]:
        assert now < r.due <= now + timedelta(hours=12)
        assert r.created_at <= d["meta"]["export_ts"]


# ---------------------------------------------------------------- import do bazy (kryterium gotowości T05)

def test_loader_t13_wczytuje_dane_demo(tmp_path, monkeypatch):
    """To samo co `python scripts/reset_demo.py`, ale do tymczasowej bazy: dane przechodzą walidację loadera."""
    from foodops.data_import.loader import reset_demo
    from foodops.engine import api

    db = tmp_path / "foodops.db"
    reset_demo(DEMO, db)
    monkeypatch.setenv("FOODOPS_DB", str(db))
    monkeypatch.setenv("FOODOPS_NOW", _plan_now().isoformat())
    inv = api.get_inventory(include_measurements=True)
    assert len(inv.lots) == len(_csv("lots.csv"))
    assert len(inv.reservations) == len(_csv("reservations.csv"))
    assert len(inv.measurements) == len(_csv("temperatures.csv"))
    assert inv.data_as_of == _yaml("meta.yaml")["export_ts"]
    mleko = next(x for x in inv.lots if x.lot.lot_id == "L-MLE-0415")
    assert mleko.available_qty == 0
