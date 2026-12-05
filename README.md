# COLDLINE

Lokalny agent AI zabezpieczający zapasy leków w małej aptece podczas blackoutu. Działa w pełni offline, na lokalnym modelu (Ollama), przez ACP w JetBrains Air. Projekt na 12. BEST Hacking League (kategoria AI, zadanie JetBrains).

> Pełna instrukcja uruchomienia agenta i panelu pojawi się w T28. Poniżej jest przygotowanie środowiska dla zespołu.

## Dla zespołu

- **Tablica zadań (status, kto):** [`docs/ZADANIA.md`](docs/ZADANIA.md) (aktualizuje się sama) i przypięte issue „📋 Tablica zadań” w zakładce [Issues](https://github.com/MoAI-PL/-BHL-AI-MoAI-/issues). W terminalu: `python3 scripts/tablica.py`.
- **Zajęcie zadania (zawsze najpierw!):** `python3 scripts/tablica.py biore T11`
- **Prompt startowy dla agenta:** [`START.md`](START.md) · **plan i zasady:** [`MASTER_PROMPT.md`](MASTER_PROMPT.md)
- **Praca:** jedno zadanie = jedna gałąź, na `main` tylko skończone zadania (scalenie po „tak” autora).

## Przygotowanie środowiska (raz)

1. Zainstaluj [Ollama](https://ollama.com) i pobierz model: `ollama pull qwen3:8b`
2. Środowisko Pythona w katalogu repo (Python 3.11–3.13):
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
   Na Windowsie: `py -3.12 -m venv .venv`, a potem `.venv\Scripts\pip install -r requirements.txt`.
3. Konfiguracja: `cp .env.example .env`
4. Sprawdzenie: `.venv/bin/python -c "import acp, ollama, pydantic, yaml, pypdf, streamlit; print('OK')"`

## Struktura

```
coldline/   silnik, agent, ACP (domain, db, rules, engine, kb, llm, agent, central)
app/        panel Streamlit (farmaceuta, centrala)
data/       sources/ (PDF), kb/ (tekst z markerami stron), rules/ (reguły z cytatami), demo/ (dane DEMO)
scripts/    narzędzia (tablica zadań, ingest, seed, testy ACP)
tests/      testy pytest i przypadki testowe
docs/       ZADANIA, ZALOZENIA, DANE, ACP, ARCHITEKTURA, AI, DEMO, TESTY
acp/ bin/   konfiguracja i skrypt startowy agenta dla JetBrains Air
var/        lokalne bazy, logi, kopie (poza gitem)
```

## Źródła i licencje

Lista bibliotek z licencjami: `requirements.txt`. Źródła danych i ich licencje: `docs/DANE.md` (T27).
