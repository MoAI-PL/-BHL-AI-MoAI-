# Tablica zadań – COLDLINE

Pasy: 🧭 Rdzeń i agent · 🛠️ ACP i interfejs · 🧠 Silnik · 🔍 Dane, źródła, testy i materiały. Statusy: 🟢 do wzięcia · ⏳ czeka (zależności niegotowe, nie zaczynamy) · 🔨 w toku · ✅ gotowe. Lista zadań do wzięcia: `python3 scripts/tablica.py wolne`.

Pełne opisy i kryteria gotowości: `MASTER_PROMPT.md`, sekcja 5.3, oraz każde issue.

<!-- TABLICA:START -->
_Ta tabela aktualizuje się sama (GitHub Action) przy każdej zmianie issue. Nie edytuj jej ręcznie._

✅ gotowe: **1** · ⬜ wolne: **33** · 🔨 w toku: **3**

**Biorę zadanie:** `python scripts/tablica.py biore T11` · **PR otwarty:** `python scripts/tablica.py przeglad T11` · **Oddaję:** `python scripts/tablica.py zwolnij T11` · **Gotowe:** PR z `Closes #<nr>` zamyka issue przy scaleniu.

„Czeka na” = zależności jeszcze niegotowe. Można zacząć na atrapie zgodnej z kontraktem (MASTER_PROMPT.md, 5.1).

| ID | Prio | Pas | Zadanie | Status | Kto | Czeka na | Issue |
|---|---|---|---|---|---|---|---|
| T01 | ★ | 🧭 | Repo, zasady, ochrona `main` | ✅ gotowe | @NadiaKlimek | — | #1 |
| T02 | ★ | 🧭 | Kontrakt w kodzie (modele, narzędzia, format reguł) | 🔨 w toku | @tatarinio | — | #2 |
| T03 | ★ | 🧭 | Model lokalny: pobranie + benchmark + wybór | 🔨 w toku | @kamil2143 | — | #3 |
| T04 | ★ | 🔍 | Wybór produktów + pobranie źródeł + `sources.yaml` | 🔨 w toku | @bianka-git | — | #4 |
| T05 | ★ | 🔍 | Reguły produktów z cytatami (weryfikacja 2 osoby) | ⬜ wolne | — | T04 | #5 |
| T06 | ★ | 🔍 | Scenariusz demo `scenario.yaml` | ⬜ wolne | — | T05 | #6 |
| T07 | P0 | 🔍 | 12 złotych przypadków testowych | ⬜ wolne | — | T06 | #7 |
| T08 | P0 | 🔍 | Pytania do mentorów → `ZALOZENIA.md` | ⬜ wolne | — | — | #8 |
| T09 | ★ | 🛠️ | Minimalny agent ACP w Air + instalator `acp.json` | ⬜ wolne | — | — | #9 |
| T10 | ★ | 🛠️ | Automatyczny test ACP `acp_smoke.py` | ⬜ wolne | — | T09 | #10 |
| T11 | ★ | 🛠️ | ACP ↔ agent (tool calls, plan, `locations`) | ⬜ wolne | — | T09, T20 | #11 |
| T12 | P0 | 🛠️ | Komendy `/…` i tryb bez modelu | ⬜ wolne | — | T11, T17 | #12 |
| T13 | P0 | 🛠️ | Zgoda operatora `request_permission` | ⬜ wolne | — | T11, T17 | #13 |
| T14 | ★ | 🧠 | SQLite + loader reguł + seed/reset demo | ⬜ wolne | — | T02 | #14 |
| T15 | ★ | 🧠 | Ocena partii `assess.py` | ⬜ wolne | — | T14 | #15 |
| T16 | ★ | 🧠 | Planer z polityką i ograniczeniami | ⬜ wolne | — | T15 | #16 |
| T17 | ★ | 🧠 | Wykonanie, przeplanowanie, czarna skrzynka | ⬜ wolne | — | T16 | #17 |
| T18 | ★ | 🛠️ | Ingest PDF + wyszukiwanie FTS5 | ⬜ wolne | — | T04 | #18 |
| T19 | P0 | 🧠 | Raport incydentu + kopie zapasowe | ⬜ wolne | — | T17 | #19 |
| T20 | ★ | 🧭 | Pętla agenta + klient Ollama + prompt systemowy | ⬜ wolne | — | T02, T03 | #21 |
| T21 | ★ | 🧭 | Strażnik liczb i źródeł | ⬜ wolne | — | T20 | #22 |
| T22 | P0 | 🧭 | Ewaluacja agenta | ⬜ wolne | — | T07, T20, T21 | #23 |
| T23 | ★ | 🛠️ | Panel farmaceuty (Streamlit) | ⬜ wolne | — | T14, T17 | #24 |
| T24 | P0 | 🧠 | Centrala – symulator i potwierdzenie incydentu | ⬜ wolne | — | T14 | #20 |
| T25 | ★ | 🔍 | Test offline i odporności | ⬜ wolne | — | T11, T17, T23 | #25 |
| T26 | P0 | 🔍 | 11 testów weryfikacyjnych → `TESTY.md` | ⬜ wolne | — | T17, T23, T24 | #26 |
| T27 | ★ | 🔍 | `docs/DANE.md` (wymóg organizatorów) | ⬜ wolne | — | T04, T05, T06 | #27 |
| T28 | P0 | 🔍 | README + `ACP.md` + `ARCHITEKTURA.md` | ⬜ wolne | — | T11, T23 | #28 |
| T29 | ★ | 🔍 | `DEMO.md` + nagranie zapasowe | ⬜ wolne | — | T11, T23, T25 | #29 |
| T30 | ★ | 🧭 | Prezentacja PDF + mail do 11:45 | ⬜ wolne | — | T22, T29 | #30 |
| T31 | P0 | 🧭 | Próba pitchu ×3 | ⬜ wolne | — | T30 | #31 |
| T32 | P1 | 🛠️ | P1: serwer MCP | ⬜ wolne | — | — | #32 |
| T33 | P1 | 🛠️ | P1: tryby sesji ACP | ⬜ wolne | — | — | #33 |
| T34 | P1 | 🧠 | P1: kopia na nośnik zewnętrzny | ⬜ wolne | — | — | #34 |
| T35 | P2 | 🧠 | P2: cena jako rozstrzygnięcie remisu | ⬜ wolne | — | — | #35 |
| T36 | P2 | 🛠️ | P2: głos (whisper.cpp) | ⬜ wolne | — | — | #36 |
| T37 | P2 | 🛠️ | P2: skan GS1 DataMatrix | ⬜ wolne | — | — | #37 |
<!-- TABLICA:END -->

## Drzemki i przerwy (zawsze ≥ 2 osoby przytomne)

| Kto | Od | Do | Kto przejmuje |
|---|---|---|---|
| | | | |
