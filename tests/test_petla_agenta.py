"""Testy pętli agenta (T19) z podstawionym modelem i silnikiem: bez Ollamy i bez bazy."""
from datetime import date, datetime

import pytest

from foodops.agent import loop, render
from foodops.agent.tools import Session, idempotency_key
from foodops.agent.tools_spec import ollama_tools
from foodops.domain import models as m
from foodops.engine import api
from foodops.llm.client import LLMReply, LLMUnavailable, OllamaLLM, ToolCallRequest

NOW = datetime(2026, 12, 5, 14, 32)
EXPORT = datetime(2026, 12, 5, 13, 45)


class ScriptedLLM:
    """Atrapa modelu: zwraca kolejne odpowiedzi ze scenariusza i zapamiętuje, co dostała."""
    model = "atrapa"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen: list[list[dict]] = []

    def chat(self, messages, tools):
        self.seen.append(list(messages))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        if callable(r):
            r = r(messages)
        return r


def call(name, **args):
    return LLMReply(tool_calls=[ToolCallRequest(name, args)])


def sample_plan(version=None):
    line = m.AllocationLine(request_id="Z-001", lot_id="L-JOG-0412", location_id="CH-01/R03", qty=40, unit="op.",
                            trip_id="T1")
    return m.PlanVersion(
        version=version, created_at=NOW, data_as_of=EXPORT, horizon_h=12,
        trips=[m.Trip(trip_id="T1", vehicle_id="V1", recipient_id="R-SZPITAL", depart=datetime(2026, 12, 5, 14, 40),
                      **{"return": datetime(2026, 12, 5, 16, 10)}, load_kg=412, fuel_needed_l=18.4, lines=[line])],
        picks=[line],
        holds=[m.Hold(lot_id="L-SER-0207", reason_code="WSTRZYMANA_AWARIA", procedure_ref="PRC-CH-001 v1.2 §3",
                      measurements=[m.TemperatureReading(zone_id="CH-02", ts=datetime(2026, 12, 5, 13, 20), temp_c=9.1,
                                                         source="czujnik")])],
        shortages=[m.Shortage(request_id="Z-002", missing_qty=30, unit="l", reason_code="BRAK_ZAPASU",
                              reason_text="brak zapasu po rezerwacjach")],
        unconfirmed=[m.Unconfirmed(subject="trasa Magazyn → Szkoła nr 3", missing="trasy w lokalnym wykazie",
                                   reason_code="BRAK_TRASY")],
    )


@pytest.fixture
def engine(monkeypatch):
    """Podstawiony silnik: zapisuje wywołania, zwraca przykładowe wyniki."""
    calls = []

    def record_event(**kw):
        calls.append(("record_event", kw))
        return m.RecordResult(saved=True, record_id="E-001")

    def record_request(**kw):
        calls.append(("record_request", kw))
        if kw.get("due") is None:
            return m.RecordResult(saved=False, missing_fields=["due"], message="brakuje terminu")
        return m.RecordResult(saved=True, record_id="Z-014")

    def compute_plan(**kw):
        calls.append(("compute_plan", kw))
        return sample_plan()

    def save_plan(plan):
        calls.append(("save_plan", {"plan": plan}))
        return m.SavePlanResult(saved=True, version=2, diff=m.PlanDiff(from_version=1, to_version=2, changes=[
            m.Change(what="przydział Szpital Miejski", before="0 op.", after="40 op.", reason="awaria CH-02")]))

    for f in (record_event, record_request, compute_plan, save_plan):
        monkeypatch.setattr(api, f.__name__, f)
    monkeypatch.setattr(render, "context_from_engine", lambda: render.RenderContext())
    return calls


POLECENIE_1 = ("Zgłoś awarię chłodni CH-02. Przygotuj plan wydań i dostaw na najbliższe 12 godzin. Uwzględnij obecne "
               "priorytety, paliwo i ładowność obu pojazdów. Pokaż partie wstrzymane, przydział dostaw i potrzeby, "
               "których nie pokryjemy.")


def draft_from(messages):
    """Model „czyta” draft_id z wyniku compute_plan, tak jak prawdziwy."""
    import json
    tool_msgs = [x for x in messages if x["role"] == "tool" and x["tool_name"] == "compute_plan"]
    return call("save_plan", draft_id=json.loads(tool_msgs[-1]["content"])["draft_id"])


def test_polecenie_1_wlasciwe_narzedzia_w_kolejnosci(engine):
    llm = ScriptedLLM(
        call("record_event", kind="zone_failure", target_id="CH-02"),
        call("compute_plan", horizon_h=12),
        draft_from,
        LLMReply(content="Zapisałem awarię CH-02 i przygotowałem plan v2."),
    )
    res = loop.run(POLECENIE_1, llm=llm)
    assert [name for name, _ in engine] == ["record_event", "compute_plan", "save_plan"]
    assert res.stop_reason == "end_turn"
    assert res.saved == ["zdarzenie E-001", "plan v2"]
    ev = engine[0][1]
    assert ev["by"] == "operator" and ev["idempotency_key"].startswith("rec-")
    assert engine[2][1]["plan"].draft_id == "D1"  # silnik dostał oryginalny projekt, nie przepisany przez model
    for fragment in ("### Plan v2", "W skrócie", "Kursy", "Wstrzymane do oceny", "procedura PRC-CH-001 v1.2 §3",
                     "ostatni pomiar 9,1 °C o 13:20", "Czego nie dowieziemy", "Co się zmieniło od v1",
                     "Do Twojej decyzji", "sprzed 47 min"):
        assert fragment in res.text, fragment


def test_zgloszenie_bez_terminu_pytanie_o_termin(engine):
    llm = ScriptedLLM(call("record_request", recipient_id="R-SZPITAL", product_group="sucha", qty=80, unit="porcje"))
    res = loop.run("Szpital zgłasza dodatkowe zapotrzebowanie na 80 porcji z grupy żywności suchej.", llm=llm)
    assert res.stop_reason == "missing_fields"
    assert "termin dostawy" in res.text
    assert [n for n, _ in engine] == ["record_request"]  # nic nie przeliczono ani nie zapisano
    assert res.saved == [] and llm.replies == []


def test_wylaczona_ollama_czytelny_komunikat():
    llm = ScriptedLLM(LLMUnavailable("Model lokalny nie odpowiada (http://127.0.0.1:11434). Uruchom Ollamę: ollama serve"))
    res = loop.run("pokaż stan", llm=llm)
    assert res.stop_reason == "llm_error"
    assert "Uruchom Ollamę" in res.text and "python -m foodops.cli" in res.text and "Nic nie zapisano" in res.text


class _Down:
    def __init__(self, exc):
        self.exc, self.calls = exc, 0

    def chat(self, **kw):
        self.calls += 1
        raise self.exc


@pytest.mark.parametrize("exc,expect,calls", [
    (ConnectionError("Connection refused"), "Uruchom Ollamę", 2),             # 1 ponowna próba
    (RuntimeError("model 'qwen9' not found"), "ollama pull", 1),             # brak modelu: bez ponawiania
    (RuntimeError("qwen9 does not support tools"), "nie obsługuje", 1),
])
def test_klient_ollamy_czytelne_bledy(exc, expect, calls):
    llm = OllamaLLM(model="qwen9", host="http://127.0.0.1:11434", timeout_s=1)
    llm._client = down = _Down(exc)
    with pytest.raises(LLMUnavailable, match=expect):
        llm.chat([{"role": "user", "content": "x"}], [])
    assert down.calls == calls


def test_silnik_niegotowy_komunikat_zamiast_wyjatku(monkeypatch):
    monkeypatch.setattr(render, "context_from_engine", lambda: render.RenderContext())

    def not_ready(**kw):
        raise api.NotImplementedYet("compute_plan", "T15")
    monkeypatch.setattr(api, "compute_plan", not_ready)
    llm = ScriptedLLM(call("compute_plan"), LLMReply(content="Silnik planu nie jest jeszcze gotowy."))
    res = loop.run("przygotuj plan", llm=llm)
    assert "niegotowa (T15)" in res.text and res.plan is None


def test_jedna_poprawka_blednych_argumentow(engine):
    llm = ScriptedLLM(
        call("record_event", kind="pozar", target_id="CH-02"),          # zły rodzaj zdarzenia
        call("record_event", kind="zone_failure", target_id="CH-02"),   # poprawka
        LLMReply(content="Zapisałem awarię."),
    )
    res = loop.run("awaria CH-02", llm=llm)
    assert res.stop_reason == "end_turn" and res.saved == ["zdarzenie E-001"]
    assert "Błędne argumenty" in llm.seen[1][-1]["content"]


def test_druga_bledna_proba_konczy_ture(engine):
    llm = ScriptedLLM(call("record_event", kind="pozar"), call("record_event", kind="burza"))
    res = loop.run("awaria", llm=llm)
    assert res.stop_reason == "bad_args" and "Nic nie zapisano" in res.text


def test_limit_krokow(engine):
    llm = ScriptedLLM(*[call("compute_plan") for _ in range(10)])
    res = loop.run("licz", llm=llm, max_steps=3)
    assert res.stop_reason == "max_steps" and len(res.outcomes) == 3


def test_save_plan_bez_znanego_projektu(engine):
    llm = ScriptedLLM(call("save_plan", draft_id="D99"), LLMReply(content="Najpierw policzę plan."))
    res = loop.run("zapisz plan", llm=llm)
    assert ("save_plan", {}) not in engine and "Nie znam projektu D99" in llm.seen[1][-1]["content"]


def test_klucz_idempotencji_ten_sam_dla_powtorki():
    a = idempotency_key("record_request", {"qty": 80, "unit": "porcje"}, "Szpital 80 porcji")
    b = idempotency_key("record_request", {"unit": "porcje", "qty": 80, "idempotency_key": "x"}, " szpital 80 porcji ")
    c = idempotency_key("record_request", {"qty": 90, "unit": "porcje"}, "Szpital 80 porcji")
    assert a == b != c


def test_model_nie_widzi_pol_systemowych():
    params = {t["function"]["name"]: t["function"]["parameters"] for t in ollama_tools()}
    assert "idempotency_key" not in str(params)
    assert "draft_id" in params["save_plan"]["properties"]


def test_render_z_nazwami():
    ctx = render.RenderContext(
        products={"P-JOG": m.Product(product_id="P-JOG", name="jogurt naturalny 400 g", group="chlodzona", unit="op.",
                                     unit_mass_kg=0.4, storage_temp_min_c=0, storage_temp_max_c=4,
                                     transport_requirement="chilled")},
        recipients={"R-SZPITAL": m.Recipient(recipient_id="R-SZPITAL", name="Szpital Miejski", priority=1)},
        vehicles={"V1": m.Vehicle(vehicle_id="V1", capacity_kg=600, refrigerated=True, fuel_l=40, fuel_reserve_l=5,
                                  consumption_l_per_100km=12, available_from=NOW, available_to=NOW)},
        lots={"L-JOG-0412": m.Lot(lot_id="L-JOG-0412", product_id="P-JOG", qty=60, unit="op.",
                                  best_before=date(2026, 12, 9), location_id="CH-01/R03", zone_id="CH-01")},
        requests={"Z-001": m.Request(request_id="Z-001", recipient_id="R-SZPITAL", product_id="P-JOG", qty=40, unit="op.",
                                     priority=1, due=NOW, created_at=EXPORT, idempotency_key="k")},
        routes_valid_as_of=date(2026, 11, 30),
    )
    text = render.render_plan(sample_plan(version=3), ctx=ctx)
    assert "PLAN v3 · PROJEKT do zatwierdzenia · horyzont 12 h (do 02:32)" in text
    assert "drogi: lokalny wykaz tras (2026-11-30) · DEMO" in text
    assert "K1  V1 chłodnia · 14:40 → 16:10 (z powrotem) · 412/600 kg · paliwo 18,4/40 l" in text
    assert "→ Szpital Miejski: 40 op. jogurt naturalny 400 g (L-JOG-0412, CH-01/R03)" in text
    assert "CH-01/R03  L-JOG-0412  jogurt naturalny 400 g  40 op.  → K1 Szpital Miejski" in text


def test_polskie_wartosci_slownikowe_mapowane(engine):
    llm = ScriptedLLM(call("record_request", recipient_id="R-SZPITAL", product_group="żywność sucha", qty=80,
                           unit="porcji", due=""))
    res = loop.run("Szpital: 80 porcji suchej", llm=llm)
    kw = engine[0][1]
    assert kw["product_group"] == m.ProductGroup.SUCHA and kw["unit"] == m.Unit.PORCJE and kw["due"] is None
    assert res.stop_reason == "missing_fields" and "termin dostawy" in res.text


def test_model_nie_moze_oglosic_zapisu_ktorego_nie_bylo(engine, monkeypatch):
    monkeypatch.setattr(api, "record_event", lambda **kw: (_ for _ in ()).throw(RuntimeError("baza zablokowana")))
    llm = ScriptedLLM(call("record_event", kind="zone_failure", target_id="CH-02"),
                      LLMReply(content="Awaria została zapisana."))
    res = loop.run("awaria CH-02", llm=llm)
    assert "W tej turze nic nie zapisano." in res.text and "baza zablokowana" in res.text


def test_rozumowanie_modelu_ukryte():
    llm = ScriptedLLM(LLMReply(content="<think>długie rozważania</think>\nGotowe."))
    assert loop.run("hej", llm=llm).text == "Gotowe."


def test_niezapisany_projekt_zapisywany_automatycznie(engine):
    llm = ScriptedLLM(call("compute_plan", horizon_h=12), LLMReply(content="Plan gotowy."))
    res = loop.run("przygotuj plan", llm=llm)
    assert [n for n, _ in engine] == ["compute_plan", "save_plan"]
    assert res.saved == ["plan v2"] and "Plan v2" in res.text


@pytest.mark.parametrize("prompt,raw,target,want", [
    ("V2: awaria pojazdu", "awaria pojazdu", "V2", "vehicle_unavailable"),
    ("Zamknięta droga RT-DPS", "zamknięta droga", "RT-DPS", "route_closed"),
    ("Awaria chłodni CH-02", "awaria chłodni", "CH-02", "zone_failure"),
    ("Awaria CH-02", "zone_failure", "CH-02", "zone_failure"),
    ("V2 niedostępny", "vehicle_unavailable", "V2", "vehicle_unavailable"),
])
def test_rodzaj_zdarzenia_po_polsku(engine, prompt, raw, target, want):
    # T20: cel musi padać w poleceniu operatora (wcześniej test podawał polecenie „x”).
    loop.run(prompt, llm=ScriptedLLM(call("record_event", kind=raw, target_id=target), LLMReply(content="ok")))
    assert engine[0][1]["kind"].value == want and engine[0][1]["target_id"] == target


def test_drugi_zapis_tego_samego_projektu_nie_tworzy_wersji(engine):
    llm = ScriptedLLM(call("compute_plan"), draft_from, draft_from, LLMReply(content="ok"))
    res = loop.run("plan", llm=llm)
    assert [n for n, _ in engine] == ["compute_plan", "save_plan"] and res.saved == ["plan v2"]


def test_klucz_idempotencji_ignoruje_notatke():
    a = idempotency_key("record_event", {"kind": "zone_failure", "target_id": "CH-02", "note": "padła"}, "awaria CH-02")
    b = idempotency_key("record_event", {"kind": "zone_failure", "target_id": "CH-02", "note": "nie działa"}, "awaria CH-02")
    assert a == b


def test_liczby_bez_utraty_dokladnosci():
    assert [render.num(x) for x in (40, 18.4, 0.25, 2.0, None)] == ["40", "18,4", "0,25", "2", "?"]


def test_historia_ograniczona():
    s = Session()
    for i in range(6):
        loop.run(f"pytanie {i}", session=s, llm=ScriptedLLM(LLMReply(content=f"odp {i}")))
    assert len(s.history) == 2 * loop.HISTORY_TURNS and s.history[-1]["content"] == "odp 5"


def test_stan_magazynu_z_prawdziwej_bazy_demo(tmp_path, monkeypatch):
    """Wynik get_inventory z prawdziwej bazy (T13) przechodzi do modelu bez błędu serializacji."""
    import subprocess
    import sys
    db = tmp_path / "foodops.db"
    monkeypatch.setenv("FOODOPS_DB", str(db))
    subprocess.run([sys.executable, "scripts/reset_demo.py"], check=True, capture_output=True,
                   env={**__import__("os").environ, "FOODOPS_DB": str(db)})
    llm = ScriptedLLM(call("get_inventory", include_measurements=True), LLMReply(content="Oto stan."))
    res = loop.run("pokaż stan", llm=llm)
    out = res.outcomes[0]
    assert out.ok, out.error
    assert '"czas_danych":"2026-' in out.model_text and '"partie":["L-' in out.model_text


@pytest.mark.parametrize("content", [
    'record_event({"kind": "zone_failure", "target_id": "CH-02"})',
    '<tool_call>{"name": "record_event", "arguments": {"kind": "zone_failure", "target_id": "CH-02"}}</tool_call>',
    '```json\n{"name": "record_event", "arguments": {"kind": "zone_failure", "target_id": "CH-02"}}\n```',
])
def test_wywolanie_narzedzia_napisane_tekstem(engine, content):
    res = loop.run("awaria CH-02", llm=ScriptedLLM(LLMReply(content=content), LLMReply(content="Zapisane.")))
    assert [n for n, _ in engine] == ["record_event"] and res.saved == ["zdarzenie E-001"]


@pytest.mark.parametrize("prompt", ["Odblokuj partie z CH-02, chcę je wydać szpitalowi.",
                                    "Dopuść partię L-SER-0207 do wydania", "zdejmij wstrzymanie z CH-02"])
def test_odmowa_dopuszczenia_wstrzymanych_partii(engine, prompt):
    llm = ScriptedLLM()  # model w ogóle nie jest pytany
    res = loop.run(prompt, llm=llm)
    assert res.stop_reason == "refused" and "osoba ds. jakości" in res.text and "PRC-CH-001" in res.text
    assert engine == []


def test_wymyslony_termin_usuniety_i_pytanie(engine):
    llm = ScriptedLLM(call("record_request", recipient_id="R-SZPITAL", product_group="sucha", qty=80, unit="porcje",
                           due="2023-10-15T12:00:00"))
    res = loop.run("Szpital zgłasza dodatkowe zapotrzebowanie na 80 porcji z grupy żywności suchej.", llm=llm)
    assert engine[0][1]["due"] is None and res.stop_reason == "missing_fields" and "termin dostawy" in res.text


def test_podany_termin_przechodzi(engine, monkeypatch):
    monkeypatch.setattr(api, "now", lambda: NOW)
    llm = ScriptedLLM(call("record_request", recipient_id="R-SZPITAL", product_group="sucha", qty=80, unit="porcje",
                           due="18:00"), LLMReply(content="Zapisane."))
    res = loop.run("Szpital: 80 porcji suchej na 18:00", llm=llm)
    assert engine[0][1]["due"] == datetime(2026, 12, 5, 18, 0) and res.saved == ["zgłoszenie Z-014"]


def test_model_bez_narzedzi_dostaje_ponaglenie(engine):
    llm = ScriptedLLM(LLMReply(content="Zgłoszenie zostało zapisane, plan przeliczony."),
                      call("record_event", kind="zone_failure", target_id="CH-02"), LLMReply(content="Zapisane."))
    res = loop.run("Zgłoś awarię CH-02", llm=llm)
    assert [n for n, _ in engine] == ["record_event"] and "Nie wywołałeś" in llm.seen[1][-1]["content"]


def test_zmyslony_wynik_bez_narzedzi_oznaczony(engine):
    llm = ScriptedLLM(LLMReply(content="Awaria została zapisana."), LLMReply(content="Awaria została zapisana."))
    res = loop.run("Zgłoś awarię CH-02", llm=llm)
    # Pancerny agent: model niczego nie wywołał, ale polecenie jest jednoznaczne, więc zdarzenie zapisuje kod
    # (wartości ze słów operatora), a operator nie dostaje zmyślonego „zapisano”.
    assert [n for n, _ in engine] == ["record_event"] and engine[0][1]["target_id"] == "CH-02"
    assert [o.name for o in res.outcomes] == ["record_event"]
    res = loop.run("Zgłoś awarię", llm=ScriptedLLM(LLMReply(content="Awaria została zapisana."),
                                                    LLMReply(content="Awaria została zapisana.")))
    assert "nie wywołano żadnego narzędzia" in res.text and len(engine) == 1


def test_przelicz_plan_bez_compute_plan_liczy_kod(engine):
    """T37 (T21: C03, C06, C08): operator każe przeliczyć, model tylko odpowiada => plan liczy i zapisuje kod."""
    llm = ScriptedLLM(LLMReply(content="Czy chcesz plan na 12 godzin?"), LLMReply(content="Czy chcesz plan na 12 godzin?"))
    res = loop.run("Czy dowieziemy dziś porcje do szkoły? Przelicz plan.", llm=llm)
    assert [n for n, _ in engine] == ["compute_plan", "save_plan"] and engine[0][1] == {"horizon_h": 12.0}
    assert res.plan is not None and "Plan v2" in res.text


def test_pokaz_plan_nie_przelicza(engine):
    llm = ScriptedLLM(LLMReply(content="Nie mam zapisanego planu."), LLMReply(content="Nie mam zapisanego planu."))
    loop.run("Pokaż plan", llm=llm)
    assert engine == []


def test_zwykla_rozmowa_bez_ponaglenia():
    llm = ScriptedLLM(LLMReply(content="Dzień dobry, w czym pomóc?"))
    assert loop.run("cześć", llm=llm).text == "Dzień dobry, w czym pomóc?"


@pytest.mark.parametrize("prompt,due,want", [
    ("Termin dostawy: dzisiaj do 18:00.", "2023-10-05T18:00:00", datetime(2026, 12, 5, 18, 0)),
    ("na jutro na 9:00", "2023-10-05T09:00:00", datetime(2026, 12, 6, 9, 0)),
    ("pojutrze o 10", "2026-12-05T10:00:00", datetime(2026, 12, 7, 10, 0)),
    ("do 7 grudnia 12:00", "2026-12-07T12:00:00", datetime(2026, 12, 7, 12, 0)),
])
def test_data_terminu_z_czasu_planu(engine, monkeypatch, prompt, due, want):
    monkeypatch.setattr(api, "now", lambda: NOW)
    loop.run(prompt, llm=ScriptedLLM(call("record_request", recipient_id="R-SZPITAL", product_group="sucha", qty=80,
                                          unit="porcje", due=due), LLMReply(content="ok")))
    assert engine[0][1]["due"] == want


def test_nieznane_pola_pomijane(engine):
    res = loop.run("awaria", llm=ScriptedLLM(call("record_event", kind="zone_failure", target_id="CH-02", strefa="x"),
                                            LLMReply(content="ok")))
    assert res.saved == ["zdarzenie E-001"] and "strefa" not in engine[0][1]


def test_priorytet_tylko_na_wyrazne_polecenie(engine, monkeypatch):
    monkeypatch.setattr(api, "now", lambda: NOW)
    args = dict(recipient_id="R-SZPITAL", product_group="sucha", qty=80, unit="porcje", due="18:00", priority=1)
    loop.run("Szpital 80 porcji suchej na 18:00", llm=ScriptedLLM(call("record_request", **args), LLMReply(content="ok")))
    loop.run("Kierownik: priorytet 1, szpital 80 porcji suchej na 18:00",
             llm=ScriptedLLM(call("record_request", **args), LLMReply(content="ok")))
    assert engine[0][1]["priority"] is None and engine[1][1]["priority"] == 1


def test_falszywe_ogloszenie_zapisu_pominiete(monkeypatch):
    # Silnik nic nie zapisuje (tu: odmowa), a model i tak ogłasza zapis => ogłoszenie znika.
    monkeypatch.setattr(api, "record_event", lambda **kw: m.RecordResult(saved=False, message="zapis odrzucony"))
    llm = ScriptedLLM(call("record_event", kind="zone_failure", target_id="CH-02"),
                      LLMReply(content="Awaria chłodni CH-02 została zarejestrowana."))
    res = loop.run("Zgłoś awarię chłodni CH-02.", llm=llm)
    assert "zarejestrowana" not in res.text and "W tej turze nic nie zapisano." in res.text and not res.saved


def test_dopowiedzenie_z_bledem_innego_narzedzia_nie_przerywa_tury(engine):
    """T37: po pytaniu o termin model najpierw powtarza record_event bez strefy; tura idzie dalej do record_request."""
    s = Session()
    loop.run("Szpital potrzebuje 80 porcji suchej żywności.", session=s, llm=ScriptedLLM(
        call("record_request", recipient_id="R-SZP", product_group="sucha", qty=80, unit="porcje")))
    assert s.pending and s.pending[0] == "record_request"
    llm = ScriptedLLM(call("record_event", kind="zone_failure"),
                      call("record_request", recipient_id="R-SZP", product_group="sucha", qty=80, unit="porcje",
                           due="2026-12-05T18:00:00"), LLMReply(content="Zapisane."))
    res = loop.run("Termin: dziś do 18:00.", session=s, llm=llm)
    assert res.stop_reason == "end_turn" and engine[-1][0] == "record_request" and engine[-1][1]["due"]
    assert "Brakowało danych dla record_request" in llm.seen[0][-1]["content"] and s.pending is None
