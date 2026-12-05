"""Dopisuje agenta Offline FoodOps do ~/.jetbrains/acp.json (T08).

Nie nadpisuje innych agentów: robi kopię acp.json.bak-<data>, dopisuje tylko nasz wpis
z bezwzględnymi ścieżkami do tego repo i wypisuje różnicę. Po zmianie: restart IDE.

  python scripts/install_acp_config.py            # zapis
  python scripts/install_acp_config.py --sprawdz  # tylko pokaż, co by się zmieniło
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = "Offline FoodOps"


def entry() -> dict:
    launcher = ROOT / "bin" / ("foodops-acp.cmd" if os.name == "nt" else "foodops-acp")
    return {
        "command": str(launcher),
        "args": [],
        # Agent działa offline na własnych narzędziach: nie podpinamy serwerów MCP z IDE (dokumentacja Air in IDEs).
        "use_idea_mcp": False,
        "use_custom_mcp": False,
        "env": {
            "FOODOPS_DB": str(ROOT / "var" / "foodops.db"),
            "OLLAMA_HOST": "http://127.0.0.1:11434",
        },
    }


def merged(current: dict) -> dict:
    new = dict(current)
    new.setdefault("default_mcp_settings", {})
    servers = dict(new.get("agent_servers") or {})
    servers[AGENT] = entry()
    new["agent_servers"] = servers
    return new


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--plik", type=Path, default=Path.home() / ".jetbrains" / "acp.json", help="ścieżka acp.json")
    p.add_argument("--sprawdz", action="store_true", help="nic nie zapisuj, pokaż różnicę")
    a = p.parse_args(argv)

    before_text = a.plik.read_text(encoding="utf-8") if a.plik.exists() else ""
    try:
        current = json.loads(before_text) if before_text.strip() else {}
    except json.JSONDecodeError as e:
        print(f"STOP: {a.plik} nie jest poprawnym JSON-em ({e}). Popraw go ręcznie, niczego nie zmieniłem.",
              file=sys.stderr)
        return 1
    after_text = json.dumps(merged(current), ensure_ascii=False, indent=2) + "\n"
    diff = "".join(difflib.unified_diff(before_text.splitlines(True), after_text.splitlines(True),
                                        str(a.plik), str(a.plik) + " (nowy)"))
    if not diff:
        print(f"Bez zmian: {AGENT} jest już w {a.plik}.")
        return 0
    print(diff)
    if a.sprawdz:
        print("Tryb --sprawdz: niczego nie zapisałem.")
        return 0
    a.plik.parent.mkdir(parents=True, exist_ok=True)
    if a.plik.exists():
        backup = a.plik.with_name(f"acp.json.bak-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(a.plik, backup)
        print(f"Kopia: {backup}")
    a.plik.write_text(after_text, encoding="utf-8")
    print(f"Zapisano {a.plik}. Zrestartuj IDE i wybierz agenta „{AGENT}” w widżecie agenta (Air) albo na liście agentów czatu.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
