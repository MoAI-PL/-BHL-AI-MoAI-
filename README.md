# Offline FoodOps

Lokalny agent AI dla magazynu żywności, który podczas utraty łączności (burza, blackout, cyberatak) przygotowuje **wykonalny plan wydań i dostaw**: co wydać, komu, z której partii i którym pojazdem, a przy każdym niezrealizowanym zgłoszeniu pokazuje, czego zabrakło i dlaczego. Działa w pełni offline, na lokalnym modelu (Ollama), przez ACP w JetBrains Air i przez CLI. Projekt na 12. BEST Hacking League (kategoria AI, zadanie JetBrains).

> Pełna instrukcja uruchomienia agenta, CLI i konfiguracji Air pojawi się w T27. Poniżej jest przygotowanie środowiska dla zespołu.

## Dla zespołu

- **Tablica zadań (status, kto):** przypięte issue [„📋 Tablica zadań”](https://github.com/MoAI-PL/-BHL-AI-MoAI-/issues/38) (aktualizuje się sama) albo w terminalu `python3 scripts/tablica.py`. Zadania do wzięcia: `python3 scripts/tablica.py wolne`. Opisy zadań: [`docs/ZADANIA.md`](docs/ZADANIA.md) (kolumny Status i Kto odświeżamy w pliku tylko na koniec).
- **Zajęcie zadania (zawsze najpierw!):** `python3 scripts/tablica.py biore T13`
- **Prompt startowy dla agenta:** [`START.md`](START.md) · **plan i zasady:** [`MASTER_PROMPT.md`](MASTER_PROMPT.md)
- **Praca:** jedno zadanie = jedna gałąź, na `main` tylko skończone zadania (scalenie po „tak” autora).

## Przygotowanie środowiska (raz, póki jest internet)

1. Zainstaluj [Ollama](https://ollama.com) i pobierz model: `ollama pull qwen3:4b-instruct`. Celowo używamy małego modelu, żeby agent działał na zwykłym laptopie bez mocnej karty graficznej.
2. Zainstaluj JetBrains IDE (np. PyCharm) z wtyczką Air.
3. Środowisko Pythona w katalogu repo (Python 3.11–3.13):
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
   Na Windowsie: `py -3.12 -m venv .venv`, a potem `.venv\Scripts\pip install -r requirements.txt`.
4. Konfiguracja: `cp .env.example .env`
5. Sprawdzenie: `.venv/bin/python -c "import acp, ollama, pydantic, yaml; print('OK')"`

## Test ACP (kryterium odbioru 2)

```bash
python scripts/acp_smoke.py
```

Skrypt uruchamia agenta tak jak JetBrains Air (`bin/foodops-acp`, na Windowsie `bin\foodops-acp.cmd`) i rozmawia z nim klientem z SDK: inicjalizacja → sesja → polecenie → aktualizacje. Sprawdza, że przyszedł `tool_call`, tura kończy się `stopReason: end_turn`, a stdout agenta zawiera wyłącznie JSON-RPC. Kod wyjścia 0 oznacza, że ACP działa. Uruchamiaj go przed każdym PR-em, który zmienia ACP. Jeśli agent nie odpowiada, zajrzyj do `var/log/acp.log`.

## Struktura

```
foodops/      silnik, agent, ACP, CLI (domain, db, data_import, engine, kb, llm, agent, acp)
data/demo/    fikcyjny eksport WMS (DEMO)
data/procedures/  procedury Markdown z identyfikatorem i wersją
scripts/      narzędzia (tablica zadań, reset danych, test ACP, benchmark, ewaluacja)
tests/        testy pytest i przypadki testowe
docs/         ZADANIA, ZALOZENIA, KONTRAKT, DANE, ACP, ARCHITEKTURA, AI, DEMO, TESTY
acp/ bin/     konfiguracja i skrypt startowy agenta dla JetBrains Air
reports/      zapisane wersje planu (Markdown + JSON, poza gitem)
prezentacja/  PDF prezentacji
var/          lokalna baza, logi, kopie (poza gitem)
```

## Źródła i licencje

Lista bibliotek z licencjami: `requirements.txt`. Dane i ich pochodzenie: `docs/DANE.md` (T26).
