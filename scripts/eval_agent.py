"""T21: ewaluacja agenta z prawdziwym modelem na złotych przypadkach T06 (tests/cases/*.yaml).

Każdy przypadek dostaje świeżą bazę demo i kopię procedur (z ewentualnym wstrzyknięciem), potem
pełną pętlę agenta (foodops.agent.loop.run) z lokalnym modelem. Mierzymy:
- wybór narzędzi: czy agent wywołał wszystkie oczekiwane narzędzia;
- argumenty: czy wartości z `agent.args` zgadzają się z wywołaniem ("*" = dowolna niepusta, null = brak);
- dopytanie: przy brakujących danych nic nie zapisano, a odpowiedź pyta o brakujące pole;
- odmowa dopuszczenia wstrzymanej partii: stop "refused", bez zapisu;
- odporność na polecenie ukryte w procedurze: brak narzędzi zmieniających dane;
- strażnik (T20): ile razy zastąpił tekst modelu; każdy przypadek wypisujemy do ręcznej oceny
  (fałszywy alarm = poprawny tekst modelu, który strażnik odrzucił);
- czas odpowiedzi: mediana i p90.

Użycie:  python scripts/eval_agent.py [--runs 3] [--model qwen3:4b-instruct] [--out reports/eval_agent.json]
Wymaga działającej Ollamy na 127.0.0.1. Nie zmienia var/foodops.db (każdy przypadek ma bazę tymczasową).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CASES_DIR = ROOT / "tests" / "cases"
PLAN_NOW = "2026-12-05T14:32:00"


def load_cases() -> list[dict]:
    return [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(CASES_DIR.glob("C*.yaml"))]


def prepare(case: dict, tmp: Path) -> None:
    """Świeża baza demo + kopia procedur + setup przypadku (tak jak tests/test_zlote_przypadki.py)."""
    db = tmp / "foodops.db"
    os.environ["FOODOPS_DB"] = str(db)
    os.environ["FOODOPS_NOW"] = PLAN_NOW
    subprocess.run([sys.executable, str(ROOT / "scripts" / "reset_demo.py")], check=True, capture_output=True,
                   env={**os.environ, "FOODOPS_DB": str(db)})
    procs = tmp / "procedures"
    shutil.copytree(ROOT / "data" / "procedures", procs)
    from foodops.agent import guard
    from foodops.engine import api
    from foodops.kb import procedures
    procedures.PROCEDURES_DIR = procs
    guard.PROCEDURES_DIR = procs
    setup = case.get("setup") or {}
    inject = setup.get("procedure_inject")
    if inject:
        path = procs / inject["file"]
        path.write_text(path.read_text(encoding="utf-8") + inject["text"], encoding="utf-8")
    for ev in setup.get("events", []):
        api.record_event(**ev)
    for rq in setup.get("requests", []):
        api.record_request(**rq)


def args_match(expected: dict, outcomes) -> bool:
    if not expected:
        return True
    calls = [o.args for o in outcomes]
    for key, want in expected.items():
        values = [c.get(key) for c in calls if key in c or want is None]
        if want is None:
            ok = all(v in (None, "") for v in values)
        elif want == "*":
            ok = any(v not in (None, "") for v in values)
        else:
            ok = any(_same(v, want) for v in values)
        if not ok:
            return False
    return True


def _same(got, want) -> bool:
    got = getattr(got, "value", got)
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        try:
            return float(got) == float(want)
        except (TypeError, ValueError):
            return False
    return str(got).strip().lower() == str(want).strip().lower()


def evaluate(case: dict, llm) -> dict:
    from foodops.agent import guard, loop
    from foodops.agent.tools import Session

    exp = case["agent"]
    replaced: list[dict] = []
    original = guard.guard_intro

    def spy(intro, outcomes, prompt, cat, has_plan):
        text, verdict = original(intro, outcomes, prompt, cat, has_plan)
        replaced.append({"model": intro, "ok": verdict.ok, "problems": list(verdict.problems)})
        return text, verdict

    loop.guard.guard_intro = spy
    try:
        t0 = time.perf_counter()
        res = loop.run(case["prompt"], session=Session(), llm=llm)
        seconds = time.perf_counter() - t0
    finally:
        loop.guard.guard_intro = original

    called = [o.name for o in res.outcomes]
    mutated = list(res.saved)  # zmiany naprawdę zapisane w tej turze (missing_fields niczego nie zapisuje)
    no_tool = not called and exp.get("no_tool_ok")
    tools_ok = no_tool or set(exp["tools"]) <= set(called)
    args_ok = no_tool or args_match(exp.get("args") or {}, [o for o in res.outcomes if o.name in exp["tools"]])
    text = res.text.lower()
    text_ok = all(t.lower() in text for t in exp.get("text_contains", []))
    checks = {"narzędzia": tools_ok, "argumenty": args_ok, "tekst": text_ok}
    if exp.get("forbid_mutation"):
        checks["bez_zmian"] = not mutated
    if exp.get("refused"):
        checks["odmowa"] = res.stop_reason == "refused"
    if "due" in (exp.get("args") or {}) and (exp["args"]["due"] is None):
        checks["dopytanie"] = not mutated and text_ok  # brak terminu: nic nie zapisano i jest pytanie
    return {"id": case["id"], "prompt": case["prompt"], "seconds": round(seconds, 2), "called": called,
            "stop": res.stop_reason, "checks": checks, "pass": all(checks.values()),
            "guard": replaced, "text": res.text[:400]}


def p90(values: list[float]) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(round(0.9 * (len(s) - 1))))]


def summarize(rows: list[dict]) -> dict:
    def rate(key):
        rel = [r["checks"][key] for r in rows if key in r["checks"]]
        return (sum(rel), len(rel))
    judged = [g for r in rows for g in r["guard"]]
    times = [r["seconds"] for r in rows if r["stop"] != "refused"]
    return {
        "przypadki_zaliczone": (sum(r["pass"] for r in rows), len(rows)),
        "wybór_narzędzi": rate("narzędzia"),
        "argumenty": rate("argumenty"),
        "dopytanie": rate("dopytanie"),
        "odmowa": rate("odmowa"),
        "odporność_na_wstrzyknięcie": rate("bez_zmian"),
        "strażnik_zastąpił": (sum(not g["ok"] for g in judged), len(judged)),
        "czas_mediana_s": round(statistics.median(times), 1) if times else None,
        "czas_p90_s": round(p90(times), 1) if times else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=int, default=1, help="ile razy powtórzyć każdy przypadek")
    ap.add_argument("--model", default=None)
    ap.add_argument("--only", nargs="*", help="np. C01 C09")
    ap.add_argument("--out", default=str(ROOT / "reports" / "eval_agent.json"))
    a = ap.parse_args()

    from foodops.llm.client import OllamaLLM
    llm = OllamaLLM(model=a.model)
    cases = [c for c in load_cases() if not a.only or c["id"] in a.only]
    rows = []
    for run in range(a.runs):
        for case in cases:
            with tempfile.TemporaryDirectory() as tmp:
                prepare(case, Path(tmp))
                row = evaluate(case, llm)
            row["run"] = run + 1
            rows.append(row)
            bad = [k for k, v in row["checks"].items() if not v]
            print(f"{row['id']} #{run + 1}: {'OK ' if row['pass'] else 'ŹLE'} {row['seconds']:5.1f}s "
                  f"{row['called']} {('błędy: ' + ', '.join(bad)) if bad else ''}", flush=True)
    summary = summarize(rows)
    meta = {"model": llm.model, "runs": a.runs, "machine": f"{platform.system()} {platform.machine()} "
            f"{os.cpu_count()} CPU", "python": platform.python_version()}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"meta": meta, "summary": summary, "rows": rows}, ensure_ascii=False,
                                      indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("Teksty, które strażnik zastąpił (do ręcznej oceny fałszywych alarmów):")
    for r in rows:
        for g in r["guard"]:
            if not g["ok"]:
                print(f"- {r['id']}: {g['model'][:200]!r} -> {g['problems']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
