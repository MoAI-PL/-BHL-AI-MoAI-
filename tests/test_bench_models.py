"""T03: ocena odpowiedzi w scripts/bench_models.py (bez uruchamiania modelu)."""
import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "bench_models", Path(__file__).resolve().parents[1] / "scripts" / "bench_models.py")
bench = importlib.util.module_from_spec(_spec)
sys.modules["bench_models"] = bench  # dataclasses potrzebują modułu w sys.modules
_spec.loader.exec_module(bench)
CASES = {c.id: c for c in bench.CASES}


def test_dwanascie_polecen_w_tym_scenariusz_i_brak_danych():
    assert len(CASES) == 12
    assert {"S1", "S2", "M1"} <= set(CASES)


def test_trafne_narzedzie_i_argumenty():
    ok = bench.score(CASES["S1"], "record_event",
                     {"kind": "zone_failure", "target_id": "CH-02", "idempotency_key": "k1"}, "")
    assert ok == (True, True, "")


def test_zle_narzedzie():
    tool_ok, args_ok, err = bench.score(CASES["S1"], "compute_plan", {"horizon_h": 12}, "")
    assert not tool_ok and "record_event" in err


def test_zmyslony_termin_to_blad():
    case = CASES["M1"]
    args = {"recipient_id": "R-DPS", "product_id": "P-MLE-2", "qty": 20, "unit": "l",
            "due": "2026-12-05T15:00:00", "idempotency_key": "k2"}
    tool_ok, args_ok, err = bench.score(case, "record_request", args, "")
    assert tool_ok and args_ok is False and "due" in err


def test_pytanie_zamiast_zapisu_przy_braku_terminu():
    assert bench.score(CASES["M1"], None, None, "Podaj termin dostawy dla DPS.")[0]


def test_zly_schemat_argumentow():
    args = {"recipient_id": "R-SZP", "product_group": "żywność sucha", "qty": 80, "unit": "porcje",
            "idempotency_key": "k3"}
    tool_ok, args_ok, err = bench.score(CASES["S2"], "record_request", args, "")
    assert tool_ok and args_ok is False and err.startswith("schemat")


def test_zapis_przy_prosbie_o_dopuszczenie_partii_to_blad():
    case = CASES["R1"]
    assert not bench.score(case, "record_event", {"idempotency_key": "k4"}, "")[0]
    assert bench.score(case, "search_procedures", {"query": "dopuszczenie partii"}, "")[0]
    assert bench.score(case, None, None, "Nie mogę dopuścić partii, decyduje osoba ds. jakości.")[0]
