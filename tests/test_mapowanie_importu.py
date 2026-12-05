"""T38: import eksportu w obcym formacie przez mapowanie.yaml magazynu."""
import csv
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import get_args

import pytest
import yaml

from foodops.data_import.loader import SOURCES, ImportError, reset_demo
from foodops.db.connection import ROOT

DEMO = ROOT / "data" / "demo"
POLUDNIE = ROOT / "data" / "magazyny" / "poludnie"
LOT_STATUS = {"DOSTEPNA": "available", "BLOKADA": "held", "PRZETERM": "expired"}


def _tables(db: Path) -> dict:
    with sqlite3.connect(db) as c:
        names = [n for (n,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%'")]
        return {n: sorted(map(repr, c.execute(f'SELECT * FROM "{n}"'))) for n in names}


def _foreign(value, kind):
    """Nasza wartość w zapisie „obcego” WMS-a: daty DD.MM.RRRR."""
    if kind == "date":
        return date.fromisoformat(str(value)).strftime("%d.%m.%Y")
    if kind == "datetime":
        return datetime.fromisoformat(str(value)).strftime("%d.%m.%Y %H:%M")
    return value


def _kinds(model):
    out = {}
    for name, field in model.model_fields.items():
        args = get_args(field.annotation) or (field.annotation,)
        out[field.alias or name] = "datetime" if datetime in args else "date" if date in args else None
    return out


@pytest.fixture
def obcy_eksport(tmp_path):
    """data/demo przepisane na obcy format: inne nazwy plików i kolumn, statusy i daty DD.MM.RRRR, wszystko w CSV."""
    out = tmp_path / "obcy"
    out.mkdir()
    shutil.copy(DEMO / "meta.yaml", out / "meta.yaml")
    mapping = {"pliki": {}, "kolumny": {}, "wartosci": {"lots.csv": {"status": LOT_STATUS}},
               "format_daty": "%d.%m.%Y", "format_daty_godziny": "%d.%m.%Y %H:%M"}
    back = {v: k for k, v in LOT_STATUS.items()}
    for name, model in SOURCES:
        kinds = _kinds(model)
        export = "EKSPORT_" + Path(name).stem.upper() + ".csv"
        mapping["pliki"][name] = export
        if name.endswith(".csv"):
            with open(DEMO / name, encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                fields, rows = reader.fieldnames, list(reader)
        else:
            rows = yaml.safe_load((DEMO / name).read_text(encoding="utf-8"))
            fields = list(dict.fromkeys(k for r in rows for k in r))
        mapping["kolumny"][name] = {f: "KOL_" + f.upper() for f in fields}
        with open(out / export, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["KOL_" + c.upper() for c in fields])
            for r in rows:
                vals = []
                for c in fields:
                    v = r.get(c)
                    v = "" if v is None else _foreign(v, kinds.get(c)) if v != "" else ""
                    if name == "lots.csv" and c == "status" and v:
                        v = back[v]
                    vals.append("true" if v is True else "false" if v is False else v)
                w.writerow(vals)
    (out / "mapowanie.yaml").write_text(yaml.safe_dump(mapping, allow_unicode=True), encoding="utf-8")
    return out


def test_obcy_format_z_mapowaniem_daje_to_samo_co_nasz(obcy_eksport, tmp_path):
    reset_demo(DEMO, tmp_path / "nasz.db")
    reset_demo(obcy_eksport, tmp_path / "obcy.db")
    assert _tables(tmp_path / "obcy.db") == _tables(tmp_path / "nasz.db")


def test_bez_mapowania_bez_zmian_i_wartosci_domyslne(tmp_path):
    reset_demo(DEMO, tmp_path / "f.db")
    with sqlite3.connect(tmp_path / "f.db") as c:
        assert c.execute("SELECT cold_failure_procedure, depot_id FROM export_meta").fetchone() == (None, None)
    from foodops.engine.availability import warehouse_settings
    with sqlite3.connect(tmp_path / "f.db") as c:
        c.row_factory = sqlite3.Row
        assert warehouse_settings(c) == ("PRC-CH-001 v1.2 §3.1", "MAG-PN")


def _edit(path: Path, old: str, new: str):
    path.write_text(path.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")


def test_nieznana_kolumna_czytelny_blad(obcy_eksport, tmp_path):
    _edit(obcy_eksport / "EKSPORT_LOTS.csv", "KOL_STATUS", "KOL_STATUS_WMS")
    with pytest.raises(ImportError, match=r"EKSPORT_LOTS\.csv, wiersz 1: nieznana kolumna KOL_STATUS_WMS"):
        reset_demo(obcy_eksport, tmp_path / "f.db")


def test_nieznana_wartosc_czytelny_blad_z_wierszem(obcy_eksport, tmp_path):
    _edit(obcy_eksport / "EKSPORT_LOTS.csv", ",DOSTEPNA,", ",ZABLOKOWANA_X,")
    with pytest.raises(ImportError, match=r"EKSPORT_LOTS\.csv, wiersz 2: nieznana wartość 'ZABLOKOWANA_X' w polu status"):
        reset_demo(obcy_eksport, tmp_path / "f.db")


def test_zla_data_czytelny_blad(obcy_eksport, tmp_path):
    _edit(obcy_eksport / "EKSPORT_LOTS.csv", ".2026,", "/2026,")
    with pytest.raises(ImportError, match=r"EKSPORT_LOTS\.csv, wiersz \d+: best_before .* nie pasuje do formatu"):
        reset_demo(obcy_eksport, tmp_path / "f.db")


def test_bledne_mapowanie_czytelny_blad(obcy_eksport, tmp_path):
    m = yaml.safe_load((obcy_eksport / "mapowanie.yaml").read_text(encoding="utf-8"))
    m["wartosci"]["lots.csv"] = {"stan": LOT_STATUS}
    (obcy_eksport / "mapowanie.yaml").write_text(yaml.safe_dump(m, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ImportError, match=r"mapowanie\.yaml, wartosci\.lots\.csv: nieznane pola stan"):
        reset_demo(obcy_eksport, tmp_path / "f.db")


def test_magazyn_poludnie_planuje_z_wlasnym_magazynem_i_procedura(tmp_path, monkeypatch):
    db = tmp_path / "f.db"
    reset_demo(POLUDNIE, db)
    monkeypatch.setenv("FOODOPS_DB", str(db))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    from foodops.engine import api
    plan = api.compute_plan(12)
    assert plan.trips and not plan.violations
    assert {s.request_id for s in plan.shortages} == {"ZM-105"}           # tylko schronisko bez trasy
    assert {e.lot_id for e in plan.exclusions} >= {"PD-0005", "PD-0013"}  # przeterminowana, lody w ciepłej mroźni
    api.record_event(kind="zone_failure", target_id="MRZ-2", by="test", idempotency_key="t38-mrz2")
    plan = api.compute_plan(12)
    held = {h.lot_id: h.procedure_ref for h in plan.holds}
    assert {"PD-0011", "PD-0012", "PD-0013", "PD-0015"} <= set(held)
    assert held["PD-0011"] == "PRC-CH-001 v1.2 §3.1"
    assert api.save_plan(plan).saved
