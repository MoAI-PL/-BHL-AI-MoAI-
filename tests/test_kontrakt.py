"""Test kontraktu T02: importy, zgodność narzędzi z api.py, podstawowe walidacje."""
import inspect
from datetime import datetime

import pytest
from pydantic import ValidationError

from foodops.agent import tools_spec
from foodops.domain import models as m
from foodops.engine import api


def test_narzedzia_z_sekcji_6_5():
    assert [t.name for t in tools_spec.TOOLS] == [
        "get_inventory", "search_procedures", "record_event", "record_request",
        "compute_plan", "save_plan", "get_plan", "diff_plans",
    ]


@pytest.mark.parametrize("spec", tools_spec.TOOLS, ids=lambda t: t.name)
def test_argumenty_narzedzia_zgadzaja_sie_z_api(spec):
    if spec.name in tools_spec.AGENT_MAPPED:
        pytest.skip("argumenty tłumaczy pętla agenta")
    params = set(inspect.signature(getattr(api, spec.name)).parameters)
    assert params == set(spec.args.model_fields), spec.name


def test_save_plan_nie_kaze_modelowi_przepisywac_planu():
    assert set(tools_spec.SavePlanArgs.model_fields) == {"draft_id"}
    assert "draft_id" in m.PlanVersion.model_fields


def test_format_ollama():
    tools = tools_spec.ollama_tools()
    assert all(t["type"] == "function" and t["function"]["parameters"]["type"] == "object" for t in tools)
    assert "$ref" not in str(tools), "schematy mają być płaskie dla małych modeli"


def test_niezaimplementowane_podaje_wlasciciela():
    with pytest.raises(api.NotImplementedYet, match="T15"):
        api.compute_plan()


def test_zgloszenie_wymaga_produktu_albo_grupy():
    base = dict(request_id="Z-1", recipient_id="R-1", qty=1, unit="op.", priority=1,
                due=datetime(2026, 12, 5, 18), created_at=datetime(2026, 12, 5, 14), idempotency_key="k")
    m.Request(**base, product_id="P-1")
    with pytest.raises(ValidationError):
        m.Request(**base)
    with pytest.raises(ValidationError):
        m.Request(**base, product_id="P-1", product_group="sucha")


def test_trasa_i_kurs_uzywaja_pol_from_i_return():
    r = m.Route.model_validate({"route_id": "T1", "from": "MAG", "to": "R-1", "distance_km": 12,
                                "drive_min": 25, "valid_as_of": "2026-11-30"})
    assert r.model_dump(by_alias=True)["from"] == "MAG"
