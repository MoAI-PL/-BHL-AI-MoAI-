# Tablica zadań – Offline FoodOps

Pasy: 🧭 Rdzeń i agent · 🛠️ ACP i CLI · 🧠 Silnik planowania · 🔍 Dane, procedury, testy i materiały. Statusy: 🟢 do wzięcia · ⏳ czeka (zależności niegotowe, nie zaczynamy) · 🔨 w toku · ✅ gotowe. Lista zadań do wzięcia: `python3 scripts/tablica.py wolne`.

Pełne opisy i kryteria gotowości: `MASTER_PROMPT.md`, sekcja 5.3, oraz każde issue. T04 to archiwum starej koncepcji.

<!-- TABLICA:START -->
_Ta tabela aktualizuje się sama (GitHub Action) przy każdej zmianie issue. Nie edytuj jej ręcznie._

⏳ czeka: **30** · ✅ gotowe: **2** · 🔨 w toku: **3** · 🟢 do wzięcia: **2**

**Biorę zadanie:** `python3 scripts/tablica.py biore T11` · **Oddaję:** `python3 scripts/tablica.py zwolnij T11` · **Gotowe:** scalony PR z `Closes #<nr>` zamyka issue.

**Do wzięcia są tylko zadania 🟢.** ⏳ = czeka na zadania z kolumny „Czeka na” (muszą być ✅), nie zaczynamy go. Lista wolnych: `python3 scripts/tablica.py wolne`.

| ID | Prio | Pas | Zadanie | Status | Kto | Czeka na | Issue |
|---|---|---|---|---|---|---|---|
| T01 | ★ | 🧭 | Repo, zasady, ochrona `main` | ✅ gotowe | @NadiaKlimek | — | #1 |
| T02 | ★ | 🧭 | Kontrakt w kodzie (modele, narzędzia, format reguł) | 🔨 w toku | @tatarinio | — | #2 |
| T03 | ★ | 🧭 | Model lokalny: pobranie + benchmark + wybór | 🔨 w toku | @kamil2143 | — | #3 |
| T04 | ★ | 🔍 | Wybór produktów + pobranie źródeł + `sources.yaml` | ✅ gotowe | @bianka-git | — | #4 |
| T05 | ★ | 🔍 | Reguły produktów z cytatami (weryfikacja 2 osoby) | 🔨 w toku | @bianka-git | — | #5 |
| T06 | ★ | 🔍 | Scenariusz demo `scenario.yaml` | ⏳ czeka | — | T05, T14 | #6 |
| T07 | P0 | 🔍 | 12 złotych przypadków testowych | ⏳ czeka | — | T06 | #7 |
| T08 | P0 | 🔍 | Pytania do mentorów → `ZALOZENIA.md` | 🟢 do wzięcia | — | — | #8 |
| T09 | ★ | 🛠️ | Minimalny agent ACP w Air + instalator `acp.json` | 🟢 do wzięcia | — | — | #9 |
| T10 | ★ | 🛠️ | Automatyczny test ACP `acp_smoke.py` | ⏳ czeka | — | T09 | #10 |
| T11 | ★ | 🛠️ | ACP ↔ agent (tool calls, plan, `locations`) | ⏳ czeka | — | T10, T18, T20 | #11 |
| T12 | P0 | 🛠️ | Komendy `/…` i tryb bez modelu | ⏳ czeka | — | T11, T17 | #12 |
| T13 | P0 | 🛠️ | Zgoda operatora `request_permission` | ⏳ czeka | — | T11, T17 | #13 |
| T14 | ★ | 🧠 | SQLite + loader reguł + seed/reset demo | ⏳ czeka | — | T02 | #14 |
| T15 | ★ | 🧠 | Ocena partii `assess.py` | ⏳ czeka | — | T14 | #15 |
| T16 | ★ | 🧠 | Planer z polityką i ograniczeniami | ⏳ czeka | — | T15 | #16 |
| T17 | ★ | 🧠 | Wykonanie, przeplanowanie, czarna skrzynka | ⏳ czeka | — | T16 | #17 |
| T18 | ★ | 🛠️ | Ingest PDF + wyszukiwanie FTS5 | ⏳ czeka | — | T02 | #18 |
| T19 | P0 | 🧠 | Raport incydentu + kopie zapasowe | ⏳ czeka | — | T17 | #19 |
| T20 | ★ | 🧭 | Pętla agenta + klient Ollama + prompt systemowy | ⏳ czeka | — | T02 | #21 |
| T21 | ★ | 🧭 | Strażnik liczb i źródeł | ⏳ czeka | — | T20 | #22 |
| T22 | P0 | 🧭 | Ewaluacja agenta | ⏳ czeka | — | T07, T17, T18, T21 | #23 |
| T23 | ★ | 🛠️ | Panel farmaceuty (Streamlit) | ⏳ czeka | — | T02, T14 | #24 |
| T24 | P0 | 🧠 | Centrala – symulator i potwierdzenie incydentu | ⏳ czeka | — | T14 | #20 |
| T25 | ★ | 🔍 | Test offline i odporności | ⏳ czeka | — | T12, T23, T24 | #25 |
| T26 | P0 | 🔍 | 11 testów weryfikacyjnych → `TESTY.md` | ⏳ czeka | — | T05, T11, T17, T23, T24 | #26 |
| T27 | ★ | 🔍 | `docs/DANE.md` (wymóg organizatorów) | ⏳ czeka | — | T05, T06 | #27 |
| T28 | P0 | 🔍 | README + `ACP.md` + `ARCHITEKTURA.md` | ⏳ czeka | — | T11, T23 | #28 |
| T29 | ★ | 🔍 | `DEMO.md` + nagranie zapasowe | ⏳ czeka | — | T13, T19, T25 | #29 |
| T30 | ★ | 🧭 | Prezentacja PDF + mail do 11:45 | ⏳ czeka | — | T22, T29 | #30 |
| T31 | P0 | 🧭 | Próba pitchu ×3 | ⏳ czeka | — | T30 | #31 |
| T32 | P1 | 🛠️ | P1: serwer MCP | ⏳ czeka | — | wszystkie ★/P0 (29 otwarte) | #32 |
| T33 | P1 | 🛠️ | P1: tryby sesji ACP | ⏳ czeka | — | wszystkie ★/P0 (29 otwarte) | #33 |
| T34 | P1 | 🧠 | P1: kopia na nośnik zewnętrzny | ⏳ czeka | — | wszystkie ★/P0 (29 otwarte) | #34 |
| T35 | P2 | 🧠 | P2: cena jako rozstrzygnięcie remisu | ⏳ czeka | — | wszystkie ★/P0/P1 (32 otwarte) | #35 |
| T36 | P2 | 🛠️ | P2: głos (whisper.cpp) | ⏳ czeka | — | wszystkie ★/P0/P1 (32 otwarte) | #36 |
| T37 | P2 | 🛠️ | P2: skan GS1 DataMatrix | ⏳ czeka | — | wszystkie ★/P0/P1 (32 otwarte) | #37 |
<!-- TABLICA:END -->

## Drzemki i przerwy (zawsze ≥ 2 osoby przytomne)

| Kto | Od | Do | Kto przejmuje |
|---|---|---|---|
| | | | |
