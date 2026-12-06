"""T40: ten sam silnik, CLI i agent na dwóch magazynach („Północ” w naszym formacie, „Południe” przez mapowanie.yaml)."""
import os
import subprocess
import sys

import pytest

from foodops.db.connection import ROOT

MAGAZYNY = {
    "polnoc": dict(source="data/demo", zone="CH-02", recipient="Szpital Miejski (DEMO)"),
    "poludnie": dict(source="data/magazyny/poludnie", zone="MRZ-2", recipient="Hospicjum „Przystań” (DEMO)"),
}


@pytest.fixture(params=list(MAGAZYNY))
def magazyn(request, tmp_path, monkeypatch):
    env = {**os.environ, "PYTHONUTF8": "1", "FOODOPS_DB": str(tmp_path / "foodops.db"),
           "FOODOPS_NOW": "2026-12-05T14:32:00", "FOODOPS_REPORT_DIR": str(tmp_path / "reports"),
           "FOODOPS_BACKUP_DIR": str(tmp_path / "backups")}
    for key in ("FOODOPS_DB", "FOODOPS_NOW", "FOODOPS_REPORT_DIR", "FOODOPS_BACKUP_DIR"):
        monkeypatch.setenv(key, env[key])
    return dict(MAGAZYNY[request.param], env=env)


def _cli(magazyn, *args):
    return subprocess.run([sys.executable, "-m", "foodops.cli", *args], cwd=ROOT, env=magazyn["env"],
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout


def test_cli_reset_i_plan_bez_zmiany_kodu(magazyn):
    assert "Wczytano dane DEMO" in _cli(magazyn, "reset", "--source", magazyn["source"])
    out = _cli(magazyn, "plan")
    assert "KURSY" in out and magazyn["recipient"] in out and "DEMO" in out


def test_agent_awaria_strefy_i_plan(magazyn):
    from foodops.agent import loop
    from foodops.agent.tools import Session
    from foodops.llm.client import LLMReply
    from test_petla_agenta import ScriptedLLM, call, draft_from

    _cli(magazyn, "reset", "--source", magazyn["source"])
    zone = magazyn["zone"]
    res = loop.run(f"Zgłoś awarię strefy {zone} i przelicz plan na 12 godzin.", session=Session(), llm=ScriptedLLM(
        call("record_event", kind="zone_failure", target_id=zone), call("compute_plan", horizon_h=12), draft_from,
        LLMReply(content="Gotowe.")))
    assert res.saved and res.plan.version == 1 and not res.plan.violations
    assert res.plan.holds and all(h.procedure_ref.startswith("PRC-CH-001") for h in res.plan.holds
                                  if h.reason_code.value == "WSTRZYMANA_AWARIA")
    assert "Plan v1" in res.text and magazyn["recipient"].replace(" (DEMO)", "") in res.text
