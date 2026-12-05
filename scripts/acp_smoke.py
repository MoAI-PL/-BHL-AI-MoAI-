"""T09: automatyczny test ACP (kryterium odbioru 2). Uruchamiaj przed każdym PR-em, który zmienia ACP.

Startuje agenta tak jak IDE (bin/foodops-acp, na Windowsie bin\\foodops-acp.cmd), rozmawia z nim klientem
z SDK `agent-client-protocol` i sprawdza:
  1. initialize: wersja protokołu i nazwa agenta „Offline FoodOps”;
  2. session/new: jest identyfikator sesji;
  3. session/prompt: przychodzą aktualizacje, w tym `tool_call`, a tura kończy się `stopReason: end_turn`;
  4. stdout agenta zawiera wyłącznie wiadomości JSON-RPC 2.0 (każda linia to obiekt JSON z "jsonrpc": "2.0").

Agent dostaje tymczasową bazę demo (FOODOPS_DB), więc test niczego nie zmienia w var/foodops.db.
Domyślne polecenie („Pokaż procedurę awarii chłodni”) obsługuje kod bez modelu, więc test działa też bez Ollamy.
Z `--prompt "Przygotuj plan wydań na 12 godzin"` sprawdza całą drogę przez model.

Użycie:  python scripts/acp_smoke.py [--prompt "..."] [--timeout 180]
Kod wyjścia 0 = wszystko w porządku, 1 = któryś warunek nie przeszedł (wypisuje który).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import acp
from acp import schema as s

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
LAUNCHER = ROOT / "bin" / ("foodops-acp.cmd" if WINDOWS else "foodops-acp")
AGENT_NAME = "Offline FoodOps"


def launch_command() -> tuple[str, list[str]]:
    if WINDOWS:
        system = os.environ.get("SystemRoot", r"C:\Windows")
        return os.path.join(system, "System32", "cmd.exe"), ["/c", str(LAUNCHER)]
    return str(LAUNCHER), []


class SmokeClient(acp.Client):
    """Klient zapisuje aktualizacje sesji; prośby o zgodę odrzuca (test niczego nie zapisuje w magazynie)."""

    def __init__(self) -> None:
        self.updates: list = []

    async def session_update(self, session_id, update, **kw):
        self.updates.append(update)

    async def request_permission(self, options, session_id, tool_call, **kw):
        return s.RequestPermissionResponse(outcome=s.DeniedOutcome(outcome="cancelled"))


async def _tee(src: asyncio.StreamReader, dst: asyncio.StreamReader, lines: list[bytes]) -> None:
    """Przepuszcza stdout agenta do klienta i zapamiętuje każdą linię do kontroli „tylko JSON-RPC”."""
    while True:
        line = await src.readline()
        if not line:
            dst.feed_eof()
            return
        lines.append(line)
        dst.feed_data(line)


def stdout_problems(lines: list[bytes]) -> list[str]:
    problems = []
    for i, raw in enumerate(lines, 1):
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            continue
        try:
            msg = json.loads(text)
        except ValueError:
            problems.append(f"linia {i} stdout to nie JSON: {text[:120]!r}")
            continue
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            problems.append(f"linia {i} stdout to nie JSON-RPC 2.0: {text[:120]!r}")
    return problems


def demo_env(directory: str) -> dict[str, str]:
    db = Path(directory) / "foodops.db"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "reset_demo.py")], check=True, capture_output=True,
                   env={**os.environ, "FOODOPS_DB": str(db)})
    return {"FOODOPS_DB": str(db), "FOODOPS_NOW": "2026-12-05T14:32:00"}


async def run(prompt: str, timeout: float) -> list[str]:
    """Zwraca listę niespełnionych warunków (pusta = sukces)."""
    failures: list[str] = []
    client = SmokeClient()
    lines: list[bytes] = []
    command, args = launch_command()
    with tempfile.TemporaryDirectory() as cwd:  # IDE startuje agenta z katalogu projektu użytkownika, nie naszego
        env = demo_env(cwd)
        async with acp.spawn_stdio_transport(command, *args, cwd=cwd, env=env) as (reader, writer, proc):
            tee = asyncio.StreamReader(limit=2 ** 24)
            pump = asyncio.create_task(_tee(reader, tee, lines))
            conn = acp.connect_to_agent(client, writer, tee)
            try:
                init = await asyncio.wait_for(conn.initialize(protocol_version=acp.PROTOCOL_VERSION), 30)
                if init.protocol_version != acp.PROTOCOL_VERSION:
                    failures.append(f"initialize: protokół {init.protocol_version}, oczekiwano {acp.PROTOCOL_VERSION}")
                title = getattr(init.agent_info, "title", None) or getattr(init.agent_info, "name", None)
                if title != AGENT_NAME:
                    failures.append(f"initialize: agent {title!r}, oczekiwano {AGENT_NAME!r}")
                sess = await asyncio.wait_for(conn.new_session(cwd=cwd, mcp_servers=[]), 30)
                if not sess.session_id:
                    failures.append("session/new: brak identyfikatora sesji")
                resp = await asyncio.wait_for(conn.prompt(
                    session_id=sess.session_id, prompt=[s.TextContentBlock(type="text", text=prompt)]), timeout)
                if resp.stop_reason != "end_turn":
                    failures.append(f"session/prompt: stopReason {resp.stop_reason!r}, oczekiwano 'end_turn'")
            except asyncio.TimeoutError:
                failures.append("agent nie odpowiedział w czasie (sprawdź var/log/acp.log)")
            except Exception as e:  # błąd protokołu albo agent padł
                failures.append(f"błąd rozmowy ACP: {type(e).__name__}: {e}")
            finally:
                await conn.close()
        if not pump.done():  # dobieramy resztę stdout do kontroli JSON-RPC
            await asyncio.wait_for(pump, 10)

    kinds = [u.session_update for u in client.updates]
    if not client.updates:
        failures.append("brak aktualizacji sesji (session/update)")
    elif "tool_call" not in kinds:
        failures.append(f"brak aktualizacji tool_call; przyszły: {kinds}")
    if not any(k == "agent_message_chunk" for k in kinds):
        failures.append(f"brak odpowiedzi tekstowej agenta; przyszły: {kinds}")
    failures += stdout_problems(lines)
    if not lines:
        failures.append("stdout agenta jest pusty")
    return failures


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--prompt", default="Pokaż procedurę awarii chłodni")
    ap.add_argument("--timeout", type=float, default=180.0, help="sekundy na odpowiedź (pierwszy start modelu trwa)")
    a = ap.parse_args()
    if not LAUNCHER.exists():
        print(f"BŁĄD: brak skryptu startowego {LAUNCHER}")
        return 1
    failures = asyncio.run(run(a.prompt, a.timeout))
    if failures:
        print("ACP smoke: BŁĄD")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("ACP smoke: OK (initialize → session/new → prompt → tool_call → end_turn; stdout tylko JSON-RPC)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
