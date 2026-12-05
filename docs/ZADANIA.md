# Lista zadań – COLDLINE

> **Żywa tablica (kto, co, status) jest w przypiętym issue [📋 Tablica zadań](https://github.com/MoAI-PL/-BHL-AI-MoAI-/issues).** Odświeża się sama. W terminalu: `python scripts/tablica.py`. Zajęcie zadania: `python scripts/tablica.py biore T11`.

**To jest stały plan. Statusów tu nie edytujemy** (każdy PR zmieniałby ten plik, a to oznacza konflikty). Żywa tablica jest w **GitHub Issues**: jedno issue = jedno zadanie. Biorąc zadanie, przypisz się do issue i dodaj etykietę `w toku`. PR ma w opisie `Closes #<nr>`, a scalenie zamyka issue. Notatki przekazania piszemy w komentarzach issue. Szczegóły i kryteria gotowości są w `MASTER_PROMPT.md`, sekcja 5.3.

Pasy: 🧭 Rdzeń i agent · 🛠️ ACP i interfejs · 🧠 Silnik · 🔍 Dane, źródła, testy i materiały

| ID | Pas | Zadanie | Zależy od |
|---|---|---|---|
| ★T01 | 🧭 | Repo, zasady, ochrona `main` | — | 
| ★T02 | 🧭 | Kontrakt w kodzie (modele, narzędzia, format reguł) | T01 | 
| ★T03 | 🧭 | Model lokalny: pobranie + benchmark + wybór | — | 
| ★T04 | 🔍 | Wybór produktów + pobranie źródeł + `sources.yaml` | — | 
| ★T05 | 🔍 | Reguły produktów z cytatami (weryfikacja 2 osoby) | T04 | 
| ★T06 | 🔍 | Scenariusz demo `scenario.yaml` | T05 | 
| T07 | 🔍 | 12 złotych przypadków testowych | T06 | 
| T08 | 🔍 | Pytania do mentorów → `ZALOZENIA.md` | — | 
| ★T09 | 🛠️ | Minimalny agent ACP w Air + instalator `acp.json` | — | 
| ★T10 | 🛠️ | Automatyczny test ACP `acp_smoke.py` | T09 | 
| ★T11 | 🛠️ | ACP ↔ agent (tool calls, plan, `locations`) | T09, T20 (atrapa) | 
| T12 | 🛠️ | Komendy `/…` i tryb bez modelu | T11, T17 | 
| T13 | 🛠️ | Zgoda operatora `request_permission` | T11, T17 | 
| ★T14 | 🧠 | SQLite + loader reguł + seed/reset demo | — (schemat z sekcji 6.3) | 
| ★T15 | 🧠 | Ocena partii `assess.py` | T14 | 
| ★T16 | 🧠 | Planer z polityką i ograniczeniami | T15 | 
| ★T17 | 🧠 | Wykonanie, przeplanowanie, czarna skrzynka | T16 | 
| ★T18 | 🛠️ | Ingest PDF + wyszukiwanie FTS5 | T04 (1 PDF) | 
| T19 | 🧠 | Raport incydentu + kopie zapasowe | T17 | 
| ★T20 | 🧭 | Pętla agenta + klient Ollama + prompt systemowy | T02, T03 | 
| ★T21 | 🧭 | Strażnik liczb i źródeł | T20 | 
| T22 | 🧭 | Ewaluacja agenta | T07, T20, T21 | 
| ★T23 | 🛠️ | Panel farmaceuty (Streamlit) | T14 (atrapa: YAML), T17 | 
| T24 | 🧠 | Centrala – symulator i potwierdzenie incydentu | T14 | 
| ★T25 | 🔍 | Test offline i odporności | T11, T17, T23 | 
| T26 | 🔍 | 11 testów weryfikacyjnych → `TESTY.md` | T17, T23, T24 | 
| ★T27 | 🔍 | `docs/DANE.md` (wymóg organizatorów) | T04–T06 | 
| T28 | 🔍 | README + `ACP.md` + `ARCHITEKTURA.md` | T11, T23 | 
| ★T29 | 🔍 | `DEMO.md` + nagranie zapasowe | T23, T11, T25 | 
| ★T30 | 🧭 | Prezentacja PDF + mail do 11:45 | T22, T29 | 
| T31 | 🧭 | Próba pitchu ×3 | T30 | 
| T32 | 🛠️ | P1: serwer MCP | ★ zamknięte | 
| T33 | 🛠️ | P1: tryby sesji ACP | ★ zamknięte | 
| T34 | 🧠 | P1: kopia na nośnik zewnętrzny | ★ zamknięte | 
| T35 | 🧠 | P2: cena jako rozstrzygnięcie remisu | P1 zamknięte | 
| T36 | 🛠️ | P2: głos (whisper.cpp) | P1 zamknięte | 
| T37 | 🛠️ | P2: skan GS1 DataMatrix | P1 zamknięte | 

## Drzemki i przerwy (zawsze ≥ 2 osoby przytomne, w tym jedna umiejąca scalać PR-y)

| Kto | Od | Do | Kto przejmuje |
|---|---|---|---|
| | | | |
