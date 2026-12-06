"""Sprawdza przed pokazem, czy na tym komputerze zadziała Offline FoodOps (panel, agent, Air).

  python scripts/sprawdz_demo.py

Niczego nie instaluje, nie pobiera i nie zmienia: tylko czyta i wypisuje OK / UWAGA / BRAK z podpowiedzią.
Działa tak samo na Windows i macOS.
"""
from __future__ import annotations

import importlib
import json
import os
import socket
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):  # polskie znaki w konsoli Windows
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

wyniki: list[tuple[str, str]] = []


def wynik(stan: str, tekst: str, rada: str = ""):
    wyniki.append((stan, tekst))
    print(f"[{stan:^5}] {tekst}" + (f"\n        -> {rada}" if rada else ""))


def python_ok():
    v = sys.version_info
    if (3, 11) <= v[:2] <= (3, 14):
        wynik("OK", f"Python {v.major}.{v.minor}.{v.micro}")
    else:
        wynik("BRAK", f"Python {v.major}.{v.minor}", "potrzebny Python 3.11–3.13 (zalecany 3.12)")
    if ".venv" not in sys.executable:
        wynik("UWAGA", f"uruchomione spoza .venv ({sys.executable})",
              "użyj .venv\\Scripts\\python (Windows) albo .venv/bin/python (macOS)")


def env_ok():
    env = ROOT / ".env"
    if not env.exists():
        wynik("BRAK", "nie ma pliku .env (bez niego plan liczy się na prawdziwym zegarze i wychodzi pusty)",
              "skopiuj .env.example do .env (Windows: copy .env.example .env)")
    elif "FOODOPS_NOW=2026" not in env.read_text(encoding="utf-8"):
        wynik("UWAGA", ".env nie ustawia FOODOPS_NOW z demo", "dopisz FOODOPS_NOW=2026-12-05T14:32:00 jak w .env.example")
    else:
        wynik("OK", ".env z czasem planu demo")


def paczki_ok() -> bool:
    brak = []
    for mod in ("pydantic", "yaml", "dotenv", "ollama", "acp"):
        try:
            importlib.import_module(mod)
        except Exception:
            brak.append(mod)
    if brak:
        wynik("BRAK", "brakuje paczek: " + ", ".join(brak), "pip install -r requirements.txt (w .venv)")
        return False
    wynik("OK", "paczki z requirements.txt")
    return True


def model_ok():
    from foodops.db.connection import setting
    host = (setting("OLLAMA_HOST", "http://127.0.0.1:11434") or "http://127.0.0.1:11434").rstrip("/")
    model = setting("FOODOPS_MODEL", "qwen3:4b-instruct")
    try:
        with urllib.request.urlopen(host + "/api/tags", timeout=2) as r:
            names = [m.get("name", "") for m in json.load(r).get("models", [])]
    except Exception:
        wynik("BRAK", f"Ollama nie odpowiada pod {host}",
              "uruchom aplikację Ollama (panel i przyciski działają bez niej, asystent AI nie)")
        return
    wanted = model if ":" in model else model + ":latest"
    if wanted in names:
        wynik("OK", f"Ollama działa, model {model} jest na dysku")
    else:
        wynik("BRAK", f"Ollama działa, ale nie ma modelu {model} (są: {', '.join(names) or 'żadne'})",
              f"ollama pull {model}  (pobieranie ok. 2,5 GB, zrób to przed pokazem, przy internecie)")


def baza_ok() -> bool:
    from foodops.db.connection import database_path
    db = database_path()
    if db.exists():
        wynik("OK", f"baza danych: {db}")
        return True
    wynik("UWAGA", f"nie ma bazy {db}", "panel wczyta dane DEMO sam przy starcie (albo: python scripts/reset_demo.py)")
    return False


def panel_ok():
    from foodops.web import server as srv
    httpd = srv.make_server(0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{httpd.server_address[1]}"
        with urllib.request.urlopen(url + "/api/stan", timeout=60) as r:
            st = json.load(r)
        with urllib.request.urlopen(url + "/", timeout=10) as r:
            html = r.read().decode("utf-8")
        assert "FoodOps" in html
        c = st["draft"]["counts"]
        if c["trips"]:
            wynik("OK", f"panel liczy plan (kursy: {c['trips']}, braki: {c['shortages']}, wstrzymania: {c['holds']})")
        else:
            # Najczęściej czas planu nie pasuje do danych: FOODOPS_NOW zmieniony bez FOODOPS_DEMO_SHIFT_H (albo odwrotnie).
            wynik("BRAK", f"plan bez kursów (czas planu {st.get('now_hm', '?')}, dane z WMS {st.get('data_as_of', '?')})",
                  "w .env: FOODOPS_NOW=2026-12-05T14:32:00 + FOODOPS_DEMO_SHIFT_H=0 albo FOODOPS_NOW=2026-12-06T10:32:00 + "
                  "FOODOPS_DEMO_SHIFT_H=20, potem python scripts/reset_demo.py")
    except Exception as e:
        wynik("BRAK", f"panel nie działa: {e}", "uruchom python -m foodops.web i przeczytaj błąd w oknie")
    finally:
        httpd.shutdown()
        httpd.server_close()
    port = int(os.environ.get("FOODOPS_WEB_PORT", "8765"))
    with socket.socket() as s:
        busy = s.connect_ex(("127.0.0.1", port)) == 0
    if busy:
        wynik("UWAGA", f"port {port} jest zajęty (może panel już działa)", "panel weźmie następny wolny port i go wypisze")


def air_ok():
    cfg = Path.home() / ".jetbrains" / "acp.json"
    if not cfg.exists():
        wynik("UWAGA", "brak ~/.jetbrains/acp.json (agent w JetBrains Air)", "python scripts/install_acp_config.py, potem restart IDE")
        return
    try:
        entry = (json.loads(cfg.read_text(encoding="utf-8")).get("agent_servers") or {}).get("Offline FoodOps")
    except Exception as e:
        wynik("BRAK", f"acp.json nie da się odczytać: {e}")
        return
    if not entry:
        wynik("UWAGA", "w acp.json nie ma agenta „Offline FoodOps”", "python scripts/install_acp_config.py, potem restart IDE")
    elif not Path(entry.get("command", "")).exists():
        wynik("BRAK", f"acp.json wskazuje nieistniejący plik: {entry.get('command')}",
              "repo jest w innym folderze: uruchom ponownie python scripts/install_acp_config.py")
    else:
        wynik("OK", "agent „Offline FoodOps” wpisany w acp.json (JetBrains Air)")


def main() -> int:
    print("Offline FoodOps: sprawdzenie przed pokazem\n")
    python_ok()
    env_ok()
    if paczki_ok():
        model_ok()
        if baza_ok():
            panel_ok()
        air_ok()
    braki = sum(1 for s, _ in wyniki if s == "BRAK")
    uwagi = sum(1 for s, _ in wyniki if s == "UWAGA")
    print("\n" + ("Wszystko gotowe do pokazu." if not braki and not uwagi
                  else f"Do poprawy (braki: {braki}, uwagi: {uwagi}). Podpowiedzi są przy strzałkach."))
    return 1 if braki else 0


if __name__ == "__main__":
    sys.exit(main())
