"""T24: test offline end-to-end (kryterium odbioru 1). Uruchamiać przy WYŁĄCZONYM internecie (Wi-Fi off).

Sprawdza po kolei i zapisuje tabelę „test / oczekiwane / jest / OK?” do var/offline_e2e.md:
  1. brak internetu (próba połączenia z publicznymi adresami ma się nie udać);
  2. lokalny model w Ollamie na 127.0.0.1;
  3. scenariusz 3.4 przez pętlę agenta z lokalnym modelem (polecenie 1, polecenie 2, dopowiedzenie terminu):
     faktyczne wywołania narzędzi w dzienniku (audit_log), awaria zapisana, plan v1 → v2, porównanie wersji;
  4. połączenia sieciowe procesu agenta i Ollamy w trakcie pracy: tylko 127.0.0.1;
  5. zabicie procesu w połowie polecenia i restart: baza cała, ponowienie niczego nie dubluje;
  6. Ollama niedostępna: CLI przechodzi cały scenariusz bez modelu, `zapytaj` daje czytelny komunikat;
  7. ACP przez skrypt startowy z modelem (scripts/acp_smoke.py).
Wszystko na tymczasowych bazach demo: var/foodops.db zostaje nietknięte.

Użycie:  python scripts/offline_e2e.py            (kod 0 = wszystkie punkty OK)
"""
from __future__ import annotations

import os
import platform
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "var" / "offline_e2e.md"
PY = sys.executable
NOW = "2026-12-05T14:32:00"
P1 = ("Zgłoś awarię chłodni CH-02. Przygotuj plan wydań i dostaw na najbliższe 12 godzin. Uwzględnij obecne "
      "priorytety, paliwo i ładowność obu pojazdów. Pokaż partie wstrzymane, przydział dostaw i potrzeby, "
      "których nie pokryjemy.")
P2 = ("Szpital zgłasza dodatkowe zapotrzebowanie na 80 porcji z grupy żywności suchej. Zapisz zgłoszenie, przelicz "
      "plan i pokaż, które wcześniejsze przydziały się zmieniły oraz dlaczego.")
P2_DUE = "Termin dostawy dla szpitala: dziś do 18:00."
WINDOWS = os.name == "nt"

rows: list[tuple[str, str, str, bool]] = []


def check(name: str, expected: str, actual: str, ok: bool) -> bool:
    rows.append((name, expected, actual.replace("|", "/").replace("\n", " ")[:300], bool(ok)))
    print(f"{'OK ' if ok else 'ŹLE'} {name}: {actual[:160]}", flush=True)
    return ok


def fresh_db(directory: Path, name: str = "foodops.db") -> Path:
    db = directory / name
    subprocess.run([PY, str(ROOT / "scripts" / "reset_demo.py")], check=True, capture_output=True,
                   env={**os.environ, "FOODOPS_DB": str(db)})
    return db


def count(db: Path, sql: str) -> int:
    with sqlite3.connect(db) as c:
        try:
            return c.execute(sql).fetchone()[0]
        except sqlite3.OperationalError:
            return 0


def cli(env: dict, *args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run([PY, "-m", "foodops.cli", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          env={**os.environ, "PYTHONUTF8": "1", **env})


# ---------------------------------------------------------------- 1. internet
def internet_off() -> None:
    reached = []
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53), ("140.82.112.3", 443)):  # Cloudflare, Google DNS, GitHub
        try:
            with socket.create_connection((host, port), timeout=3):
                reached.append(f"{host}:{port}")
        except OSError:
            pass
    check("Brak internetu", "brak połączenia z 1.1.1.1, 8.8.8.8, github.com",
          "osiągalne: " + ", ".join(reached) if reached else "żaden publiczny adres nieosiągalny", not reached)


# ---------------------------------------------------------------- 2. model lokalny
def local_model() -> bool:
    import json
    import urllib.request
    model = os.environ.get("FOODOPS_MODEL", "qwen3:4b-instruct")
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
            names = [m["name"] for m in json.load(r)["models"]]
    except Exception as e:
        return check("Lokalny model (Ollama 127.0.0.1)", f"{model} na liście modeli", f"Ollama nie odpowiada: {e}", False)
    return check("Lokalny model (Ollama 127.0.0.1)", f"{model} na liście modeli", ", ".join(names), model in names)


# ---------------------------------------------------------------- 4. połączenia sieciowe
def _connections() -> list[tuple[str, str, str]]:
    """(proces, adres zdalny, stan) dla procesów Pythona i Ollamy."""
    found = []
    if WINDOWS:
        names = {}
        for line in subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                                   errors="replace").stdout.splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) > 1:
                names[parts[1]] = parts[0]
        for line in subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                                   errors="replace").stdout.splitlines():
            parts = line.split()
            if len(parts) == 5 and parts[0] == "TCP":
                proc = names.get(parts[4], "?").lower()
                if "python" in proc or "ollama" in proc or "llama" in proc:
                    found.append((proc, parts[2], parts[3]))
    else:
        out = subprocess.run(["lsof", "-i", "-P", "-n"], capture_output=True, text=True, errors="replace").stdout
        for line in out.splitlines()[1:]:
            parts = line.split()
            proc = parts[0].lower()
            if ("python" in proc or "ollama" in proc or "llama" in proc) and "->" in line:
                remote = line.split("->")[1].split()[0]
                found.append((proc, remote, parts[-1].strip("()")))
    return found


class NetWatch:
    """Próbkuje połączenia co 0,5 s w trakcie pracy agenta."""

    def __init__(self):
        self.seen: set[tuple[str, str, str]] = set()
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.is_set():
            try:
                self.seen |= set(_connections())
            except Exception:
                pass
            self._stop.wait(0.5)

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join(5)


def _local(addr: str) -> bool:
    host = addr.rsplit(":", 1)[0].strip("[]")
    return host in ("127.0.0.1", "::1", "0.0.0.0", "::", "*", "localhost") or host.startswith("127.")


# ---------------------------------------------------------------- 3. scenariusz przez agenta
def scenario(tmp: Path) -> None:
    db = fresh_db(tmp, "scenariusz.db")
    os.environ["FOODOPS_DB"] = str(db)
    os.environ["FOODOPS_NOW"] = NOW
    os.environ["FOODOPS_REPORT_DIR"] = str(tmp / "reports")
    from foodops.agent import loop
    from foodops.agent.tools import Session

    session = Session(operator="test-offline")
    times = []
    with NetWatch() as net:
        t0 = time.perf_counter()
        r1 = loop.run(P1, session=session)
        times.append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        r2 = loop.run(P2, session=session)
        times.append(time.perf_counter() - t0)
        r3 = None
        if r2.stop_reason == "missing_fields":
            t0 = time.perf_counter()
            r3 = loop.run(P2_DUE, session=session)
            times.append(time.perf_counter() - t0)

    tools1 = [o.name for o in r1.outcomes]
    calls = count(db, "SELECT COUNT(*) FROM audit_log WHERE actor LIKE 'agent%'")
    check("Polecenie 1: model wywołał narzędzia", "record_event + compute_plan (+ save_plan) w dzienniku",
          f"narzędzia: {tools1}; wpisów agenta w audit_log: {calls}",
          {"record_event", "compute_plan"} <= set(tools1) and calls >= 2)
    events = count(db, "SELECT COUNT(*) FROM events WHERE target_id = 'CH-02'")
    holds = len(r1.plan.holds) if r1.plan else 0
    ch02_out = [ln.lot_id for t in (r1.plan.trips if r1.plan else []) for ln in t.lines if ln.location_id.startswith("CH-02")]
    check("Polecenie 1: awaria CH-02 i plan", "1 zdarzenie, partie z CH-02 wstrzymane i nie wydawane, plan v1",
          f"zdarzenia CH-02: {events}; wstrzymane: {holds}; wydania z CH-02: {len(ch02_out)}; "
          f"plan v{getattr(r1.plan, 'version', None)}", events == 1 and holds > 0 and not ch02_out
          and getattr(r1.plan, "version", None) == 1)
    asked = r2.stop_reason == "missing_fields" and "termin" in r2.text.lower()
    check("Polecenie 2: pytanie o brakujący termin", "agent pyta o termin, nic nie zapisuje",
          f"stop: {r2.stop_reason}; zapisano: {r2.saved}; „{r2.text[:80]}”", asked and not r2.saved)
    last = r3 or r2
    reqs = count(db, "SELECT COUNT(*) FROM requests WHERE recipient_id = 'R-SZP' AND qty = 80")
    ver = getattr(last.plan, "version", None)
    check("Polecenie 2 + termin: zgłoszenie, plan v2, porównanie", "zgłoszenie szpitala zapisane, plan v2, różnice v1→v2",
          f"zgłoszenia 80 porcji: {reqs}; plan v{ver}; różnice: {'tak' if last.diff else 'nie'}; narzędzia: "
          f"{[o.name for o in last.outcomes]}", reqs == 1 and ver == 2 and last.diff is not None)
    check("Czas odpowiedzi agenta", "każda tura < 60 s", ", ".join(f"{t:.1f} s" for t in times), max(times) < 60)
    outside = sorted({f"{p} → {a} ({s})" for p, a, s in net.seen if not _local(a)})
    check("Połączenia sieciowe w trakcie pracy", "tylko 127.0.0.1 (agent ↔ Ollama)",
          f"próbek połączeń: {len(net.seen)}; poza 127.0.0.1: {outside or 'brak'}", not outside)


# ---------------------------------------------------------------- 5. zabicie w połowie i restart
def kill_restart(tmp: Path) -> None:
    db = fresh_db(tmp, "zabicie.db")
    env = {**os.environ, "PYTHONUTF8": "1", "FOODOPS_DB": str(db), "FOODOPS_NOW": NOW,
           "FOODOPS_REPORT_DIR": str(tmp / "reports-k")}
    proc = subprocess.Popen([PY, "-m", "foodops.cli", "zapytaj", P1], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 60
    while time.time() < deadline and proc.poll() is None:
        if count(db, "SELECT COUNT(*) FROM events") >= 1:   # awaria zapisana, plan jeszcze się liczy
            break
        time.sleep(0.1)
    killed_running = proc.poll() is None
    proc.kill()
    proc.wait(10)
    with sqlite3.connect(db) as c:
        integrity = c.execute("PRAGMA integrity_check").fetchone()[0]
    ev_after_kill = count(db, "SELECT COUNT(*) FROM events")
    rerun = cli({"FOODOPS_DB": str(db), "FOODOPS_NOW": NOW, "FOODOPS_REPORT_DIR": str(tmp / "reports-k")}, "zapytaj", P1)
    ev_after = count(db, "SELECT COUNT(*) FROM events")
    plan = cli({"FOODOPS_DB": str(db), "FOODOPS_NOW": NOW}, "plan")
    check("Zabicie procesu w połowie i restart",
          "baza cała (integrity ok), ponowienie polecenia nie dubluje awarii, plan działa",
          f"zabity w trakcie: {'tak' if killed_running else 'nie (skończył wcześniej)'}; integrity: {integrity}; "
          f"zdarzenia po zabiciu: {ev_after_kill}, po ponowieniu: {ev_after}; plan po restarcie: kod {plan.returncode}",
          integrity == "ok" and ev_after == 1 and rerun.returncode == 0 and plan.returncode == 0)


# ---------------------------------------------------------------- 6. Ollama niedostępna → CLI
def cli_without_model(tmp: Path) -> None:
    db = fresh_db(tmp, "cli.db")
    env = {"FOODOPS_DB": str(db), "FOODOPS_NOW": NOW, "OLLAMA_HOST": "http://127.0.0.1:9",
           "FOODOPS_REPORT_DIR": str(tmp / "reports-c")}
    steps = [("awaria", "CH-02"), ("plan", "--zapisz"),
             ("zgloszenie", "R-SZP", "80", "porcje", "sucha", "2026-12-05T18:00"), ("plan", "--zapisz"),
             ("roznice", "1", "2"), ("procedura", "awaria chłodni wstrzymanie partii")]
    codes, outs = [], []
    for st in steps:
        r = cli(env, *st)
        codes.append(r.returncode)
        outs.append(r.stdout + r.stderr)
    ok_steps = all(c == 0 for c in codes) and not any("Traceback" in o for o in outs)
    check("Ollama wyłączona: scenariusz w CLI", "awaria, plan v1, zgłoszenie, plan v2, różnice, procedura: kod 0",
          f"kody: {codes}; plan v2: {'PLAN v2' in outs[3]}; różnice: {bool(outs[4].strip())}",
          ok_steps and "PLAN v2" in outs[3])
    r = cli(env, "zapytaj", "Pokaż stan magazynu", timeout=120)
    text = r.stdout + r.stderr
    check("Ollama wyłączona: `zapytaj`", "czytelny komunikat z podpowiedzią CLI, bez wyjątku",
          re.sub(r"\s+", " ", text.strip())[-160:], "Traceback" not in text and "foodops.cli plan" in text)


# ---------------------------------------------------------------- 7. ACP z modelem
def acp_with_model() -> None:
    r = subprocess.run([PY, str(ROOT / "scripts" / "acp_smoke.py"), "--prompt", "Przygotuj plan wydań i dostaw na 12 godzin"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                       env={**os.environ, "PYTHONUTF8": "1"})
    check("ACP przez skrypt startowy, z modelem", "kod 0: tool_call, end_turn, stdout tylko JSON-RPC",
          r.stdout.strip().splitlines()[0] if r.stdout.strip() else r.stderr[-160:], r.returncode == 0)


def write_report() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    head = (f"# Test offline end-to-end (T24)\n\nUruchomiono: {datetime.now():%Y-%m-%d %H:%M}, "
            f"{platform.node()}, "
            f"Python {sys.version.split()[0]}, model {os.environ.get('FOODOPS_MODEL', 'qwen3:4b-instruct')}\n\n")
    table = ["| Test | Oczekiwane | Jest | OK? |", "|---|---|---|---|"]
    table += [f"| {n} | {e} | {a} | {'✅' if ok else '❌'} |" for n, e, a, ok in rows]
    OUT.write_text(head + "\n".join(table) + "\n", encoding="utf-8")


def main() -> int:
    print("Test offline end-to-end. Internet powinien być wyłączony.\n", flush=True)
    internet_off()
    have_model = local_model()
    # Na Windowsie baza z kroku scenariusza bywa jeszcze otwarta przy sprzątaniu: nie przerywamy przez to raportu.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        tmp = Path(d)
        for step in ((lambda: scenario(tmp)) if have_model else None, lambda: kill_restart(tmp),
                     lambda: cli_without_model(tmp), acp_with_model if have_model else None):
            if step is None:
                continue
            try:
                step()
            except Exception as e:  # jeden zepsuty punkt nie przerywa reszty
                check(getattr(step, "__name__", "krok"), "bez wyjątku", f"{type(e).__name__}: {e}", False)
    write_report()
    bad = sum(not ok for *_, ok in rows)
    print(f"\nWynik: {len(rows) - bad}/{len(rows)} OK. Tabela: {OUT}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
