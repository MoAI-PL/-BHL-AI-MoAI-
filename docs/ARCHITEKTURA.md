# Architektura Offline FoodOps

Jedna zasada trzyma cały projekt: **liczy kod, model tylko wybiera narzędzia i tłumaczy wynik.** JetBrains Air (ACP),
panel operatora w przeglądarce, terminal (CLI) i testy wołają ten sam silnik przez jedno wejście, `foodops/engine/api.py`. Dzięki temu ten sam plan
wychodzi w Air, w CLI bez modelu i w testach.

## Schemat

```
 JetBrains Air (ACP po stdio)                 Terminal: python -m foodops.cli
   bin/foodops-acp(.cmd)                         (bez modelu: awaria, zgloszenie, plan, roznice…)
          │                                             │                 │
          ▼                                             │      zapytaj    │
   foodops/acp_server.py                                │   (z modelem)   │
   foodops/acp/bridge.py      ── zdarzenia → karty      ▼                 │
   foodops/acp/permission.py  ── zgoda przed zapisem                      │
          │                                                               │
          └──────────────►  foodops/agent/loop.py  ◄──── Ollama 127.0.0.1 │
                              │  guard.py   strażnik liczb i źródeł       │
                              │  tools.py   walidacja argumentów (pydantic)│
                              │  render.py  stały format odpowiedzi 4.2   │
                              ▼                                           │
                     foodops/engine/api.py   ◄────────────────────────────┘
                     (jedyne wejście do silnika)
   ┌──────────────┬─────────────┬──────────────┬─────────────┬────────────┬────────────┐
availability.py allocation.py transport.py   validate.py  versions.py   events.py   report.py
dostępność,     przydział      kursy: czas,   niezmienniki  wersje       zdarzenia,  plan_v<N>
wstrzymania,    FEFO do        ładowność,     całego planu  planu i      zgłoszenia, .md + .json
kolejność FEFO  zgłoszeń       paliwo                       różnice      idempotencja
                              │
          SQLite var/foodops.db  ◄── import eksportu WMS (data/demo/, foodops/data_import/loader.py)
          FTS5: procedury data/procedures/*.md (foodops/kb/procedures.py)
          audit_log: czarna skrzynka (foodops/audit.py) · var/backups: kopie (foodops/backup.py)
```

## Droga jednego polecenia

Przykład: operator pisze w Air „Zgłoś awarię chłodni CH-02 i przygotuj plan”.

1. **Air → `acp_server.py`:** `session/prompt` z tekstem. Serwer uruchamia pętlę agenta w osobnym wątku.
2. **Router i strażnik (`guard.py`):** prośby, których model nie może spełnić (np. dopuszczenie wstrzymanej partii),
   i pytania o procedury obsługuje kod, bez modelu.
3. **Pętla (`loop.py`) → model:** model dostaje prompt systemowy i listę narzędzi, a odpowiada wywołaniem narzędzia,
   np. `record_event(zone_failure, CH-02)`.
4. **Walidacja (`tools.py`):** argumenty sprawdza schemat pydantic; nieznane pola odpadają, zmyślone daty i priorytety
   są odrzucane, klucz idempotencji dopisuje system. Maksymalnie 6 kroków i jedna poprawka błędnych argumentów.
5. **Zgoda (`permission.py`):** przed każdym zapisem Air pokazuje „Zapisz / Odrzuć” z podglądem zmiany. Odrzucenie
   = nic się nie zmienia, wpis w dzienniku.
6. **Silnik (`api.py`):** zapis zdarzenia wstrzymuje partie z CH-02; `compute_plan` liczy dostępność, przydział
   FEFO i kursy; `validate.py` sprawdza cały plan; `save_plan` zapisuje nową wersję i raport.
7. **Odpowiedź:** `bridge.py` zamienia każde narzędzie na kartę w Air (`tool_call` / `tool_call_update`, z klikalnym
   źródłem procedury), a `render.py` składa plan z danych. Zdania modelu przechodzą przez strażnika: liczba,
   identyfikator albo źródło, których nie ma w wynikach narzędzi, nie trafią do operatora.

CLI (`awaria`, `plan --zapisz`, `roznice`…) pomija kroki 2–5 i woła `api.py` bezpośrednio, więc działa bez modelu.

**Panel operatora (`foodops/web/`)** robi to samo co CLI, tylko przyciskami: `server.py` (serwer HTTP z biblioteki
standardowej, wyłącznie `127.0.0.1`) woła `api.py`, a `view.py` zamienia plan na dane z nazwami odbiorców i liczy
„co się zmieniło” funkcją `versions.compare` (projekt kontra ostatnia zapisana wersja). Podgląd zdarzenia tylko czyta;
zapis wymaga kliknięcia i nagłówka panelu. „Zapytaj agenta” uruchamia `agent/loop.py` z tą samą zgodą przed zapisem co
w Air (karta „Zapisz / Odrzuć” w przeglądarce zamiast okna IDE).

## Narzędzia agenta

| Narzędzie | Co robi | Zapisuje? |
|---|---|---|
| `get_inventory` | stan partii, rezerwacje, pomiary, odbiorcy, pojazdy, trasy | nie |
| `search_procedures` | fragmenty procedur z ID, wersją, sekcją i linią pliku | nie |
| `record_event` | awaria strefy, pojazdu, trasy (wstrzymuje partie zgodnie z PRC-CH-001) | tak, za zgodą |
| `record_request` | nowe zgłoszenie odbiorcy | tak, za zgodą |
| `compute_plan` | projekt planu: kursy, lista kompletacyjna, wstrzymania, braki z przyczyną | nie |
| `save_plan` | zapis projektu jako nowej wersji (stan magazynu się nie zmienia) | tak, za zgodą |
| `get_plan`, `diff_plans` | zapisana wersja i różnice między wersjami z powodami | nie |

Definicje i schematy: `foodops/agent/tools_spec.py`. Kontrakt danych: `foodops/domain/models.py`, opis w
[`KONTRAKT.md`](KONTRAKT.md).

## Jak chronimy przed błędami modelu

| Warstwa | Gdzie | Co daje |
|---|---|---|
| model nie liczy | `engine/` | każda liczba w planie pochodzi z silnika, nie z modelu |
| schemat argumentów | `agent/tools.py`, `tools_spec.py` | model nie przekaże pola ani wartości spoza kontraktu |
| strażnik liczb i źródeł | `agent/guard.py` | zdanie z liczbą, ID albo źródłem spoza wyników nie trafia do operatora |
| stały format odpowiedzi | `agent/render.py` | plan zawsze wygląda tak samo i składa go kod |
| walidator planu | `engine/validate.py` | plan sprzeczny z danymi (np. ponad zapas, ponad ładowność) nie zostanie zapisany |
| idempotencja | `engine/events.py` | powtórzone polecenie niczego nie dubluje |
| zgoda operatora | `acp/permission.py` | bez „Zapisz” nic nie trafia do bazy |
| czarna skrzynka i kopie | `audit.py`, `backup.py` | każdy krok agenta w `audit_log`, kopie bazy przed i po zmianie |

Pomiary modelu, ewaluacja i błędy, które łapie kod: [`AI.md`](AI.md).

## Dane

- **Wejście:** fikcyjny „ostatni eksport WMS” w `data/demo/` (CSV i YAML): produkty, strefy, lokalizacje, partie,
  rezerwacje, pomiary temperatury, odbiorcy, zgłoszenia, pojazdy, trasy. Opis: [`DANE.md`](DANE.md).
- **Import z innego WMS-a:** opcjonalny `mapowanie.yaml` w folderze magazynu tłumaczy pliki, kolumny, wartości i daty
  na nasz format przed walidacją; `meta.yaml` podaje magazyn startowy tras i procedurę awarii chłodni. Przykład:
  `data/magazyny/poludnie/`.
- **Baza:** SQLite `var/foodops.db` (poza gitem). `python scripts/reset_demo.py` wczytuje eksport od nowa.
- **Procedury:** pliki Markdown w `data/procedures/` z ID, wersją i sekcjami; indeks pełnotekstowy FTS5.
- **Wyjście:** wersje planu w bazie i w `reports/plan_v<N>.md` + `.json`.

## Jak rozbudować

- **Nowy magazyn:** eksport + `meta.yaml` + `mapowanie.yaml`, bez zmiany kodu: [`NOWY_MAGAZYN.md`](NOWY_MAGAZYN.md).
- **Nowa procedura:** plik Markdown w `data/procedures/` z ID i wersją. Wyszukiwanie zobaczy ją po `reset_demo.py`.
- **Nowe narzędzie:** funkcja w `engine/api.py` + schemat argumentów w `agent/tools_spec.py`. Air pokaże je
  automatycznie jako kartę narzędzia.
- **Nowy interfejs:** wystarczy wołać `engine/api.py`; ACP, CLI i panel operatora są tylko cienkimi warstwami.

## Technologie

Python 3.11–3.14, SQLite (FTS5), pydantic, Ollama z modelem `qwen3:4b-instruct`, SDK `agent-client-protocol` (ACP po
stdio). Wszystkie licencje są permisywne; pełna lista w [`README.md`](../README.md), sekcja 9.
