"""T09: scripts/acp_smoke.py: wykrywanie śmieci na stdout i pełny przebieg przez skrypt startowy."""
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("acp_smoke", ROOT / "scripts" / "acp_smoke.py")
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


def test_stdout_tylko_json_rpc():
    ok = [b'{"jsonrpc": "2.0", "id": 0, "result": {}}\n', b"\n"]
    assert smoke.stdout_problems(ok) == []
    bad = smoke.stdout_problems(ok + [b"Ladowanie modelu...\n", b'{"id": 1}\n'])
    assert len(bad) == 2 and "nie JSON:" in bad[0] and "JSON-RPC" in bad[1]


def test_smoke_konczy_sie_kodem_0():
    res = subprocess.run([sys.executable, str(ROOT / "scripts" / "acp_smoke.py"), "--timeout", "120"],
                         capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "ACP smoke: OK" in res.stdout
