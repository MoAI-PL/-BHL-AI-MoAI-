# Tablica zadań – Offline FoodOps

Pasy: 🧭 Rdzeń i agent · 🛠️ ACP i CLI · 🧠 Silnik planowania · 🔍 Dane, procedury, testy i materiały. Statusy: 🟢 do wzięcia · ⏳ czeka (zależności niegotowe, nie zaczynamy) · 🔨 w toku · ✅ gotowe. Lista zadań do wzięcia: `python3 scripts/tablica.py wolne`.

Pełne opisy i kryteria gotowości: `MASTER_PROMPT.md`, sekcja 5.3, oraz każde issue.

<!-- TABLICA:START -->
_Ta tabela aktualizuje się sama (GitHub Action) przy każdej zmianie issue; commit podpisuje osoba, która zmieniła status. Nie edytuj jej ręcznie._

⏳ czeka: **8** · ✅ gotowe: **31** · 🔨 w toku: **1** · 🟢 do wzięcia: **1**

**Biorę zadanie:** `python3 scripts/tablica.py biore T10` · **Oddaję:** `python3 scripts/tablica.py zwolnij T10` · **Gotowe:** scalony PR z `Closes #<nr>` zamyka issue.

**Do wzięcia są tylko zadania 🟢.** ⏳ = czeka na zadania z kolumny „Czeka na” (muszą być ✅), nie zaczynamy go. Lista wolnych: `python3 scripts/tablica.py wolne`.

| ID | Prio | Pas | Zadanie | Status | Kto | Czeka na | Issue |
|---|---|---|---|---|---|---|---|
| T01 | ★ | 🧭 | Repo i zasady | ✅ gotowe | @NadiaKlimek | — | #1 |
| T02 | ★ | 🧭 | Kontrakt w kodzie | ✅ gotowe | @NadiaKlimek | — | #80 |
| T03 | ★ | 🧭 | Model lokalny | ✅ gotowe | @kamil2143 | — | #81 |
| T04 | ★ | 🔍 | Procedury lokalne | ✅ gotowe | @bianka-git | — | #82 |
| T05 | ★ | 🔍 | Dane demo | ✅ gotowe | @kamil2143 | — | #83 |
| T06 | P0 | 🔍 | Złote przypadki testowe | ✅ gotowe | @kamil2143 | — | #84 |
| T07 | P0 | 🔍 | Pytania do mentorów | ✅ gotowe | — | — | #85 |
| T08 | ★ | 🛠️ | Minimalny agent ACP w Air | ✅ gotowe | @NadiaKlimek | — | #86 |
| T09 | ★ | 🛠️ | Automatyczny test ACP | ✅ gotowe | @kamil2143 | — | #87 |
| T10 | ★ | 🛠️ | ACP ↔ agent | ✅ gotowe | @kamil2143 | — | #88 |
| T11 | ★ | 🛠️ | CLI | ✅ gotowe | @tatarinio | — | #89 |
| T12 | P0 | 🛠️ | Zgoda operatora w Air | ✅ gotowe | @kamil2143 | — | #90 |
| T13 | ★ | 🧠 | Baza i import | ✅ gotowe | @tatarinio | — | #91 |
| T14 | ★ | 🧠 | Dostępność partii | ✅ gotowe | @tatarinio | — | #92 |
| T15 | ★ | 🧠 | Przydział i transport | ✅ gotowe | @tatarinio | — | #93 |
| T16 | ★ | 🧠 | Walidator, wersje i różnice | ✅ gotowe | @tatarinio | — | #94 |
| T17 | ★ | 🧭 | Wyszukiwanie w procedurach | ✅ gotowe | @bianka-git | — | #95 |
| T18 | ★ | 🧠 | Zdarzenia i zgłoszenia | ✅ gotowe | @bianka-git | — | #96 |
| T19 | ★ | 🧭 | Pętla agenta | ✅ gotowe | @NadiaKlimek | — | #97 |
| T20 | ★ | 🧭 | Strażnik liczb i źródeł | ✅ gotowe | @kamil2143 | — | #98 |
| T21 | P0 | 🧭 | Ewaluacja agenta | ✅ gotowe | @kamil2143 | — | #99 |
| T22 | P0 | 🧠 | Czarna skrzynka i kopie zapasowe | ✅ gotowe | @bianka-git | — | #100 |
| T23 | ★ | 🧠 | Raport planu | ✅ gotowe | @tatarinio | — | #101 |
| T24 | ★ | 🔍 | Test offline end-to-end | ✅ gotowe | @kamil2143 | — | #102 |
| T25 | ★ | 🔍 | Testy akceptacyjne | ✅ gotowe | @kamil2143 | — | #103 |
| T26 | ★ | 🔍 | `docs/DANE.md` (wymóg organizatorów) | ✅ gotowe | @kamil2143 | — | #104 |
| T27 | ★ | 🔍 | README po polsku + `docs/ACP.md` + `docs/ARCHITEKTURA.md` | ✅ gotowe | @NadiaKlimek | — | #105 |
| T28 | ★ | 🔍 | `docs/DEMO.md` i nagranie zapasowe | 🟢 do wzięcia | — | — | #106 |
| T29 | ★ | 🧭 | Prezentacja (maks. 8 slajdów, PDF) | ⏳ czeka | — | T28 | #107 |
| T30 | P0 | 🧭 | Próba pitchu ×3 z zegarkiem | ⏳ czeka | — | T29 | #109 |
| T31 | P1 | 🧭 | Analityk wiadomości | ⏳ czeka | — | rdzeń ★/P0 (1 otwarte) | #110 |
| T32 | P1 | 🧠 | Estymacja temperatury chłodni | ⏳ czeka | — | rdzeń ★/P0 (1 otwarte) | #111 |
| T33 | P1 | 🛠️ | Arkusze do druku | ⏳ czeka | — | rdzeń ★/P0 (1 otwarte) | #112 |
| T34 | P2 | 🧭 | Skan zdjęcia kartki zgłoszenia | ⏳ czeka | — | rdzeń ★/P0 (1 otwarte) | #113 |
| T35 | P2 | 🛠️ | Serwer MCP | ⏳ czeka | — | rdzeń ★/P0 (1 otwarte) | #114 |
| T36 | P2 | 🛠️ | Tryby sesji ACP | ⏳ czeka | — | rdzeń ★/P0 (1 otwarte) | #115 |
| T37 | P0 | 🧭 | Ponowne sprawdzenie pętli agenta na pełnym silniku | ✅ gotowe | @kamil2143 | — | #129 |
| T38 | P0 | 🧠 | Mapowanie magazynu w imporcie | ✅ gotowe | @kamil2143 | — | #153 |
| T39 | P0 | 🔍 | Drugi magazyn demo w obcym formacie | ✅ gotowe | @kamil2143 | — | #154 |
| T40 | P0 | 🔍 | Nowy magazyn bez programowania | ✅ gotowe | @kamil2143 | — | #155 |
| T41 | P0 | 🛠️ | Panel operatora (web, offline) | 🔨 w toku | @NadiaKlimek | — | #163 |
<!-- TABLICA:END -->

## Drzemki i przerwy (zawsze ≥ 2 osoby przytomne)

| Kto | Od | Do | Kto przejmuje |
|---|---|---|---|
| | | | |
