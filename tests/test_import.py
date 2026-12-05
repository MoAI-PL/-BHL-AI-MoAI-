from datetime import datetime
import sqlite3
import subprocess
import sys

import pytest

from foodops.data_import.loader import ImportError, reset_demo
from foodops.db.connection import ROOT
from foodops.engine.api import get_inventory


@pytest.fixture
def demo(tmp_path):
    files = {
        "meta.yaml": "export_ts: 2026-12-05T13:45:00\nwarehouse: DEMO\ndemo: true\n",
        "products.csv": "product_id,name,group,unit,unit_mass_kg,storage_temp_min_c,storage_temp_max_c,transport_requirement\nP,Ryz,sucha,kg,1,0,25,ambient\n",
        "zones.csv": "zone_id,type\nZ,sucha\nX,sucha\n",
        "locations.csv": "location_id,zone_id,rack\nL,Z,R1\n",
        "lots.csv": "lot_id,product_id,qty,unit,best_before,location_id,zone_id\nA,P,8,kg,2027-01-01,L,Z\n",
        "routes.csv": "route_id,from,to,distance_km,drive_min,valid_as_of\n",
        "recipients.yaml": "- {recipient_id: R, name: DEMO, priority: 1, route_id: BRAK}\n",
        "reservations.csv": "reservation_id,lot_id,qty,for_recipient_id\nRE,A,3,R\n",
        "temperatures.csv": "zone_id,ts,temp_c,source\nZ,2026-12-05T13:45:00,10,czujnik\nX,2026-12-05T13:45:00,12,czujnik\n",
        "requests.yaml": "[]\n",
        "vehicles.yaml": "[]\n",
    }
    for name, value in files.items():
        (tmp_path / name).write_text(value, encoding="utf-8")
    return tmp_path


def test_reset_script_and_filtered_inventory(demo, monkeypatch):
    db = demo / "var" / "foodops.db"
    monkeypatch.setenv("FOODOPS_DB", str(db))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "reset_demo.py"), "--source", str(demo)],
        check=True,
    )
    result = get_inventory(product_id="P", include_measurements=True)
    assert result.data_as_of == datetime(2026, 12, 5, 13, 45)
    assert result.plan_now == datetime(2026, 12, 5, 14, 32)
    assert [(row.lot.lot_id, row.reserved_qty, row.available_qty) for row in result.lots] == [("A", 3, 5)]
    assert [row.reservation_id for row in result.reservations] == ["RE"]
    assert [row.zone_id for row in result.measurements] == ["Z"]
    assert get_inventory(zone_id="X").lots == []
    assert get_inventory().measurements == []
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)


@pytest.mark.parametrize("bad_value", ["błąd", "9"])
def test_failed_reset_preserves_previous_export(demo, monkeypatch, bad_value):
    db = demo / "foodops.db"
    monkeypatch.setenv("FOODOPS_DB", str(db))
    reset_demo(demo, db)
    lots = demo / "lots.csv"
    updated = lots.read_text(encoding="utf-8").replace(",8,", f",{bad_value},")
    if bad_value == "9":
        updated = updated.replace("L,Z", "BRAK,Z")
    lots.write_text(updated, encoding="utf-8")
    with pytest.raises(ImportError, match="lots.csv, wiersz 2"):
        reset_demo(demo, db)
    assert get_inventory().lots[0].lot.qty == 8
