"""Windows z kodowaniem cp1250: przekierowane wyjście CLI nie może wywracać się na znaku „→”."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_cli_z_przekierowanym_wyjsciem_cp1250(tmp_path):
    env = {**os.environ, "PYTHONIOENCODING": "cp1250", "FOODOPS_DB": str(tmp_path / "foodops.db"),
           "FOODOPS_BACKUP_DIR": str(tmp_path / "backups"), "FOODOPS_NOW": "2026-12-05T14:32:00"}
    env.pop("PYTHONUTF8", None)

    def cli(*args):
        res = subprocess.run([sys.executable, "-m", "foodops.cli", *args], cwd=ROOT, env=env,
                             capture_output=True, timeout=60)
        assert res.returncode == 0, res.stderr.decode("utf-8", errors="replace")
        return res.stdout.decode("utf-8")

    cli("reset")
    cli("awaria", "CH-02")
    assert "→" in cli("plan", "--zapisz")
    cli("zgloszenie", "R-SZP", "80", "porcje", "sucha", "2026-12-05T20:00")
    assert "→" in cli("plan", "--zapisz")
    assert "→" in cli("roznice", "v1", "v2")
