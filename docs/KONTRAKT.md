# Kontrakt w kodzie (T02)

Wspólne ustalenia, na których pracują wszyscy: nazwy danych, funkcje silnika i narzędzia modelu. **Zmiana kontraktu = osobny PR ogłoszony zespołowi.** Źródło: `MASTER_PROMPT.md`, sekcje 6.3, 6.5 i 8.

## Trzy pliki

| Plik | Co ustala |
|---|---|
| `foodops/domain/models.py` | modele danych (pydantic): magazyn, zgłoszenia, transport, plan, wyniki narzędzi, kody przyczyn 8.8 |
| `foodops/engine/api.py` | **jedyne wejście do silnika**: agent, ACP i CLI wołają tylko te funkcje |
| `foodops/agent/tools_spec.py` | narzędzia dla modelu: nazwa, opis po polsku, schemat argumentów i wyniku; `ollama_tools()` daje format dla Ollamy |

## Funkcje silnika i kto je wypełnia

| Funkcja | Zwraca | Zmienia stan? | Wypełnia |
|---|---|---|---|
| `now()` | czas planu `FOODOPS_NOW` | nie | T13 |
| `get_inventory(product_id?, zone_id?, include_measurements?)` | `InventoryResult` | nie | T13 |
| `search_procedures(query, procedure_id?)` | `list[ProcedureHit]` | nie | T17 |
| `record_event(kind, target_id, by, idempotency_key, ts?, note?)` | `RecordResult` | tak | T18 |
| `record_request(recipient_id, qty, unit, due, idempotency_key, product_id? \| product_group?, priority?, note?)` | `RecordResult` | tak | T18 |
| `compute_plan(horizon_h=12)` | `PlanVersion` (projekt, z `violations`) | nie | T15 (+ walidacja T16) |
| `save_plan(plan)` | `SavePlanResult` (wersja + `PlanDiff`) | tylko wersja planu | T16 |
| `get_plan(version?)` | `PlanVersion` | nie | T16 |
| `diff_plans(from_version, to_version)` | `PlanDiff` | nie | T16 |

Dopóki funkcja nie jest gotowa, rzuca `NotImplementedYet` z numerem zadania. **Nie robimy własnych atrap**: w testach agenta i CLI łapiemy ten wyjątek albo podmieniamy funkcję przez `monkeypatch`.

## Najważniejsze ustalenia

- **Ilości** zawsze z jednostką (`Unit`: `szt.`, `op.`, `kg`, `l`, `porcje`). `porcje` tylko w zgłoszeniach; przeliczenie przez `Product.portions_per_unit` (8.3).
- **Zgłoszenie** ma dokładnie jedno z pól `product_id` albo `product_group` (walidator).
- **Zapisy** (`record_*`) mają `idempotency_key`. Powtórzenie zwraca ten sam wynik z `duplicate=True`. Brak danych zwraca `saved=False` i `missing_fields`; agent pyta o te pola.
- **Pojazd** może mieć puste parametry (ładowność, paliwo, spalanie). Wtedy kurs trafia do `unconfirmed` z kodem `BRAK_PARAMETRU_POJAZDU`, bez zgadywania.
- **Pola `from` i `return`** (słowa zarezerwowane w Pythonie) w kodzie to `Route.from_` i `Trip.return_`; w CSV/JSON zostają `from` i `return` (alias, `model_dump(by_alias=True)`).
- **Zapis planu przez model:** narzędzie `save_plan` przyjmuje tylko `draft_id` z wyniku `compute_plan`. Model nie przepisuje planu (mógłby zmienić liczby). Pętla agenta (T19) trzyma projekty w sesji i woła `api.save_plan(plan)` z oryginałem.
- **Słowniki w `InventoryResult`** (`products`, `recipients`, `vehicles`, `routes`, `requests`): opcjonalne listy, które T13 wypełnia, żeby raport 4.2 pokazywał nazwy („Szpital Miejski”, „jogurt naturalny 400 g”) zamiast identyfikatorów.
- **Pola wypełniane przez system, nie przez model:** `idempotency_key` (liczony z treści zapisu i polecenia, więc powtórka nic nie dubluje) i `by` w `record_event` (operator sesji). Model ich nie widzi w schemacie narzędzi.
- **Czas:** wszystkie `datetime` bez strefy, czas lokalny magazynu (tak jak `FOODOPS_NOW`).
- **Plan** to projekt (`status="projekt"`). `violations` niepuste => `save_plan` odmawia zapisu (8.5). Zapis nie zmniejsza stanu magazynu (8.6).
- **Kody przyczyn** tylko z `ReasonCode` (8.8); każdy brak, wstrzymanie i wyłączenie ma kod i opis.

## Sprawdzenie

```bash
python -c "import foodops.domain.models, foodops.engine.api, foodops.agent.tools_spec"
python -m pytest -q tests/test_kontrakt.py
```

Test pilnuje, że argumenty każdego narzędzia zgadzają się z sygnaturą funkcji w `api.py`.
