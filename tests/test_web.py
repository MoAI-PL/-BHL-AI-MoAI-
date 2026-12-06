"""T41: panel operatora w przeglądarce. Prawdziwy serwer HTTP na 127.0.0.1, tymczasowa baza demo, bez modelu."""
import json
import re
import sqlite3
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "foodops" / "web" / "static"


@pytest.fixture()
def panel(tmp_path, monkeypatch):
    db = tmp_path / "foodops.db"
    env = {"FOODOPS_DB": str(db), "FOODOPS_NOW": "2026-12-05T14:32:00", "FOODOPS_REPORT_DIR": str(tmp_path / "rep"),
           "FOODOPS_BACKUP_DIR": str(tmp_path / "bak")}
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "reset_demo.py")], check=True, capture_output=True,
                   env={**__import__("os").environ, **env})
    from foodops.web import server as srv
    srv._drafts.clear()
    httpd = srv.make_server(0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(path, body=None, header=True):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(base + path, data=data, method="GET" if body is None else "POST")
        req.add_header("Content-Type", "application/json")
        if header and body is not None:
            req.add_header("X-FoodOps", "1")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if r.headers.get_content_type() == "application/json" else raw.decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    call.db = db
    call.httpd = httpd
    yield call
    httpd.shutdown()
    httpd.server_close()


def _events(db):
    with sqlite3.connect(db) as c:
        return c.execute("SELECT count(*) FROM events").fetchone()[0]


def test_tylko_lokalnie_i_bez_zasobow_z_sieci(panel):
    assert panel.httpd.server_address[0] == "127.0.0.1"
    code, html = panel("/")
    assert code == 200 and "FoodOps" in html and "Sytuacja" in html
    for f in STATIC.rglob("*"):
        if f.suffix not in {".html", ".js", ".css", ".svg"}:
            continue  # czcionki .woff2 i licencja leżą lokalnie w static/fonts
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"""(src|href)\s*=\s*["']https?://|url\(\s*["']?https?://|fetch\(\s*["']https?://|@import""", text), f.name


def test_zapis_wymaga_naglowka_panelu(panel):
    code, out = panel("/api/zapis", {"kind": "zone_failure", "target": "CH-02"}, header=False)
    assert code == 403 and _events(panel.db) == 0


def test_scenariusz_przyciskami_bez_modelu(panel):
    code, st = panel("/api/stan")
    assert code == 200 and st["saved_version"] is None and st["draft"]["counts"]["trips"] >= 1 and not st["alarms"]
    code, saved = panel("/api/plan/zapisz", {"draft_id": st["draft"]["draft_id"]})
    assert saved["ok"] and saved["version"] == 1

    # podgląd niczego nie zapisuje
    code, prev = panel("/api/podglad", {"kind": "zone_failure", "target": "CH-02"})
    assert code == 200 and prev["headline"].startswith("7 partii z CH-02") and "PRC-CH-001" in prev["source"]
    assert _events(panel.db) == 0

    code, rec = panel("/api/zapis", {"kind": "zone_failure", "target": "CH-02", "key": "k1"})
    assert rec["ok"] and rec["id"] == "E-001"
    code, again = panel("/api/zapis", {"kind": "zone_failure", "target": "CH-02", "key": "k1"})
    assert again["duplicate"] and _events(panel.db) == 1          # podwójny klik niczego nie dubluje

    code, st = panel("/api/stan")
    assert st["alarms"][0]["title"] == "Awaria chłodni CH-02" and st["alarms"][0]["held"] == 7
    assert st["draft"]["counts"]["holds"] == 7 and st["changes"]["from"] == 1
    worse = [i for i in st["changes"]["items"] if i["kind"] == "worse"]
    assert worse and all("wstrzymana" in i["reason"] for i in worse)
    code, saved = panel("/api/plan/zapisz", {"draft_id": st["draft"]["draft_id"]})
    assert saved["version"] == 2
    code, stale = panel("/api/plan/zapisz", {"draft_id": st["draft"]["draft_id"]})
    assert code == 400 and "nieaktualny" in stale["message"]

    # polecenie 2: szpital +80 porcji żywności suchej
    code, rec = panel("/api/zapis", {"type": "request", "recipient": "R-SZP", "group": "sucha", "qty": "80",
                                     "unit": "porcje", "due": "2026-12-05T18:00", "key": "k2"})
    assert rec["ok"]
    code, st = panel("/api/stan")
    new = [i for i in st["changes"]["items"] if i["kind"] == "new"]
    assert new and new[0]["who"].startswith("Szpital Miejski") and new[0]["what"] == "żywność sucha"


def test_brak_danych_to_czytelny_komunikat(panel):
    code, out = panel("/api/zapis", {"type": "request", "recipient": "R-SZP", "group": "sucha", "qty": "80",
                                     "unit": "porcje", "key": "k3"})
    assert code == 200 and not out["ok"] and "Brakuje" in out["message"]


def test_tryb_scisly_panel_nie_pokazuje_zdan_modelu(monkeypatch):
    from foodops.agent.loop import AgentResult
    from foodops.web.server import describe
    result = AgentResult(text="Tekst z kodu.", intro="Zdanie modelu.", stop_reason="end_turn")
    monkeypatch.setenv("FOODOPS_STRICT", "1")
    assert describe(result)["intro"] == "" and describe(result)["text"] == "Tekst z kodu."
    monkeypatch.setenv("FOODOPS_STRICT", "0")
    assert describe(result)["intro"] == "Zdanie modelu."
