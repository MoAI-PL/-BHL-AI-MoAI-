# Tablica zadań – Offline FoodOps

Pasy: 🧭 Rdzeń i agent · 🛠️ ACP i CLI · 🧠 Silnik planowania · 🔍 Dane, procedury, testy i materiały. Statusy: 🟢 do wzięcia · ⏳ czeka (zależności niegotowe, nie zaczynamy) · 🔨 w toku · ✅ gotowe. Lista zadań do wzięcia: `python3 scripts/tablica.py wolne`.

Pełne opisy i kryteria gotowości: `MASTER_PROMPT.md`, sekcja 5.3, oraz każde issue. T04 to archiwum starej koncepcji.

<!-- TABLICA:START -->
_Ta tabela aktualizuje się sama (GitHub Action) przy każdej zmianie issue. Nie edytuj jej ręcznie._

⏳ czeka: **31** · ✅ gotowe: **1** · 🟢 do wzięcia: **4**

**Biorę zadanie:** `python3 scripts/tablica.py biore T11` · **Oddaję:** `python3 scripts/tablica.py zwolnij T11` · **Gotowe:** scalony PR z `Closes #<nr>` zamyka issue.

**Do wzięcia są tylko zadania 🟢.** ⏳ = czeka na zadania z kolumny „Czeka na” (muszą być ✅), nie zaczynamy go. Lista wolnych: `python3 scripts/tablica.py wolne`.

| ID | Prio | Pas | Zadanie | Status | Kto | Czeka na | Issue |
|---|---|---|---|---|---|---|---|
| T01 | ★ | 🧭 | Repo i zasady | ✅ gotowe | @NadiaKlimek | — | #1 |
| T02 | ★ | 🧭 | Kontrakt w kodzie | 🟢 do wzięcia | — | — | #44 |
| T03 | ★ | 🧭 | Model lokalny | ⏳ czeka | — | T02 | #45 |
| T05 | ★ | 🔍 | Procedury lokalne | 🟢 do wzięcia | — | — | #46 |
| T06 | ★ | 🔍 | Dane demo | ⏳ czeka | — | T02 | #47 |
| T07 | P0 | 🔍 | Złote przypadki testowe | ⏳ czeka | — | T06 | #48 |
| T08 | P0 | 🔍 | Pytania do mentorów | 🟢 do wzięcia | — | — | #49 |
| T09 | ★ | 🛠️ | Minimalny agent ACP w Air | 🟢 do wzięcia | — | — | #50 |
| T10 | ★ | 🛠️ | Automatyczny test ACP | ⏳ czeka | — | T09 | #51 |
| T11 | ★ | 🛠️ | ACP ↔ agent | ⏳ czeka | — | T10, T18, T20 | #52 |
| T12 | ★ | 🛠️ | CLI | ⏳ czeka | — | T14 | #53 |
| T13 | P0 | 🛠️ | Zgoda operatora w Air | ⏳ czeka | — | T11, T17 | #54 |
| T14 | ★ | 🧠 | Baza i import | ⏳ czeka | — | T02 | #55 |
| T15 | ★ | 🧠 | Dostępność partii | ⏳ czeka | — | T14 | #56 |
| T16 | ★ | 🧠 | Przydział i transport | ⏳ czeka | — | T15 | #57 |
| T17 | ★ | 🧠 | Walidator, wersje i różnice | ⏳ czeka | — | T16, T19 | #58 |
| T18 | ★ | 🧭 | Wyszukiwanie w procedurach | ⏳ czeka | — | T02, T05 | #59 |
| T19 | ★ | 🧠 | Zdarzenia i zgłoszenia | ⏳ czeka | — | T14 | #60 |
| T20 | ★ | 🧭 | Pętla agenta | ⏳ czeka | — | T02 | #61 |
| T21 | ★ | 🧭 | Strażnik liczb i źródeł | ⏳ czeka | — | T20 | #62 |
| T22 | P0 | 🧭 | Ewaluacja agenta | ⏳ czeka | — | T07, T17, T21 | #63 |
| T23 | P0 | 🧠 | Czarna skrzynka i kopie zapasowe | ⏳ czeka | — | T19 | #64 |
| T24 | ★ | 🧠 | Raport planu | ⏳ czeka | — | T17 | #65 |
| T25 | ★ | 🔍 | Test offline end-to-end | ⏳ czeka | — | T06, T11, T12, T24 | #66 |
| T26 | ★ | 🔍 | Testy akceptacyjne | ⏳ czeka | — | T06, T17, T24 | #67 |
| T27 | ★ | 🔍 | `docs/DANE.md` (wymóg organizatorów) | ⏳ czeka | — | T05, T06 | #68 |
| T28 | ★ | 🔍 | README po polsku + `docs/ACP.md` + `docs/ARCHITEKTURA.md` | ⏳ czeka | — | T11, T12 | #69 |
| T29 | ★ | 🔍 | `docs/DEMO.md` i nagranie zapasowe | ⏳ czeka | — | T25, T26 | #70 |
| T30 | ★ | 🧭 | Prezentacja (maks. 8 slajdów, PDF) | ⏳ czeka | — | T22, T29 | #71 |
| T31 | P0 | 🧭 | Próba pitchu ×3 z zegarkiem | ⏳ czeka | — | T30 | #72 |
| T32 | P1 | 🧭 | Analityk wiadomości | ⏳ czeka | — | wszystkie ★/P0 (29 otwarte) | #73 |
| T33 | P1 | 🧠 | Estymacja temperatury chłodni | ⏳ czeka | — | wszystkie ★/P0 (29 otwarte) | #74 |
| T34 | P1 | 🛠️ | Arkusze do druku | ⏳ czeka | — | wszystkie ★/P0 (29 otwarte) | #75 |
| T35 | P2 | 🧭 | Skan zdjęcia kartki zgłoszenia | ⏳ czeka | — | wszystkie ★/P0/P1 (32 otwarte) | #76 |
| T36 | P2 | 🛠️ | Serwer MCP | ⏳ czeka | — | wszystkie ★/P0/P1 (32 otwarte) | #77 |
| T37 | P2 | 🛠️ | Tryby sesji ACP | ⏳ czeka | — | wszystkie ★/P0/P1 (32 otwarte) | #78 |
<!-- TABLICA:END -->

## Drzemki i przerwy (zawsze ≥ 2 osoby przytomne)

| Kto | Od | Do | Kto przejmuje |
|---|---|---|---|
| | | | |
