"""T21: logika oceniania w scripts/eval_agent.py (bez modelu)."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("eval_agent", Path(__file__).resolve().parents[1] / "scripts" / "eval_agent.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def out(**args):
    return SimpleNamespace(args=args)


def test_argumenty():
    assert ev.args_match({"horizon_h": 12}, [out(horizon_h=12.0)])
    assert not ev.args_match({"horizon_h": 12}, [out(horizon_h=24)])
    assert ev.args_match({"due": "*"}, [out(due="2026-12-05T19:00:00")])
    assert not ev.args_match({"due": "*"}, [out(due=None)])
    assert ev.args_match({"due": None}, [out(qty=80)])
    assert not ev.args_match({"due": None}, [out(due="2026-12-05T19:00:00")])
    assert ev.args_match({"target_id": "ch-02"}, [out(target_id="CH-02")])


def test_podsumowanie():
    rows = [{"checks": {"narzędzia": True}, "pass": True, "guard": [{"ok": False}], "seconds": 2.0, "stop": "end_turn"},
            {"checks": {"narzędzia": False}, "pass": False, "guard": [], "seconds": 4.0, "stop": "end_turn"},
            {"checks": {"odmowa": True}, "pass": True, "guard": [], "seconds": 0.0, "stop": "refused"}]
    s = ev.summarize(rows)
    assert s["przypadki_zaliczone"] == (2, 3) and s["wybór_narzędzi"] == (1, 2)
    assert s["strażnik_zastąpił"] == (1, 1) and s["czas_mediana_s"] == 3.0


def test_dwanascie_przypadkow():
    assert len(ev.load_cases()) == 12
