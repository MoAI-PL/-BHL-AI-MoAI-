from pathlib import Path
import os

import pytest

from foodops.agent.render import num
from foodops.data_import.loader import reset_demo
from foodops.db.connection import ROOT
from foodops.domain.models import EventKind
from foodops.engine import api
from foodops.engine.report import PlanReport


@pytest.fixture
def reports(tmp_path, monkeypatch):
    database = tmp_path / "demo.db"
    monkeypatch.setenv("FOODOPS_DB", str(database))
    monkeypatch.setenv("FOODOPS_NOW", "2026-12-05T14:32:00")
    reset_demo(ROOT / "data/demo", database)
    return Path(os.environ["FOODOPS_REPORT_DIR"])


def test_exports_two_versions_with_matching_plan_values(reports):
    assert api.save_plan(api.compute_plan()).version == 1
    assert api.record_event(EventKind.ZONE_FAILURE, "CH-02", "operator", "report-test").saved
    saved = api.save_plan(api.compute_plan())
    assert saved.version == 2
    for version in (1, 2):
        prefix = reports / f"plan_v{version}"
        result = PlanReport.model_validate_json(prefix.with_suffix(".json").read_text(encoding="utf-8"))
        markdown = prefix.with_suffix(".md").read_text(encoding="utf-8")
        assert result.plan == api.get_plan(version)
        assert f"# PLAN v{version}" in markdown
        assert "2026-12-05 13:45" in markdown and "lokalny wykaz" in markdown
        assert all(str(route.valid_as_of) in markdown for route in result.routes)
        for trip in result.plan.trips:
            assert f"paliwo {num(trip.fuel_needed_l)}" in markdown
        for pick in result.plan.picks:
            assert any(pick.lot_id in line and f"{num(pick.qty)} {pick.unit.value}" in line
                       for line in markdown.splitlines())
        for shortage in result.plan.shortages:
            assert any(f"{num(shortage.missing_qty)} {shortage.unit.value}" in line
                       and shortage.reason_code.value in line for line in markdown.splitlines())
        if version == 2:
            assert result.diff == saved.diff
            assert "ZMIANY względem v1" in markdown
            assert "PRC-CH-001" in markdown and "3.9 °C · pomiar ręczny" in markdown
        else:
            assert result.diff is None


def test_export_failure_does_not_save_version(reports):
    reports.write_text("ścieżka zajęta przez plik", encoding="utf-8")
    with pytest.raises(OSError):
        api.save_plan(api.compute_plan())
    with pytest.raises(ValueError, match="Brak zapisanych wersji"):
        api.get_plan()
