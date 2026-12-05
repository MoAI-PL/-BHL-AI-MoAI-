# Testy

Wszystko poza punktami „wymaga IDE” uruchamia jedno polecenie: `pytest -q` (stan 2026-12-05: 409 testów OK, 1 pominięty).

## Kryteria odbioru: status (MASTER_PROMPT 8.9)

| # | Kryterium | Jak sprawdzone | Rodzaj | Status |
|---|---|---|---|---|
| 1 | Cały scenariusz offline, lokalny model potwierdzony wywołaniem narzędzia | `scripts/offline_e2e.py` (tabela niżej) | prawdziwy model, Wi-Fi wyłączone | ✅ 12/12 |
| 2 | ACP: inicjalizacja, sesja, polecenie, aktualizacje, koniec odpowiedzi; to samo w Air | `scripts/acp_smoke.py`, `tests/test_acp_server.py`, `tests/test_acp_bridge.py`; ręcznie w Air (`docs/ACP.md`, zrzuty `docs/img/acp-air-*.png`) | proces bez modelu + atrapa + **IDE ręcznie** | ✅ |
| 3 | Plan bazowy → awaria CH-02 → partie z CH-02 znikają z wydań, raport wskazuje procedurę i wstrzymania | `tests/test_akceptacja.py::test_k3_*` | silnik, bez modelu | ✅ |
| 4 | Zgłoszenie szpitala: zmiana przydziału albo uzasadnienie + porównanie wersji | `tests/test_akceptacja.py::test_k4_*` | silnik, bez modelu | ✅ |
| 5 | Brak paliwa, za ciężki ładunek, brak trasy, powtórzony zapis, suma wydań ≤ zapas | `tests/test_akceptacja.py::test_k5_*`, złote przypadki `tests/test_zlote_przypadki.py` (T06) | silnik, bez modelu | ✅ |
| 6 | README po polsku, konfiguracja Air, kolejność poleceń demo | `README.md` przećwiczony od zera na czystej kopii repo (macOS): instalacja, `.env`, dane demo, `pytest`, CLI, `acp_smoke.py`, instalator `acp.json` | dokumentacja + przebieg | ✅ |

### Szczegóły kryteriów 3–5 (`tests/test_akceptacja.py`, świeża baza demo, czas planu 14:32)

| Test | Sprawdza |
|---|---|
| `test_k3_plan_bazowy_wydaje_partie_z_ch02` | przed awarią plan v1 wydaje partie z CH-02 (punkt odniesienia) |
| `test_k3_po_awarii_partie_z_ch02_znikaja_z_wydan_i_sa_wstrzymane` | po `zone_failure CH-02` plan v2: zero wydań i kompletacji z CH-02; każda partia z CH-02 wstrzymana (z pomiarami i `PRC-CH-001`) albo wyłączona z powodem |
| `test_k3_raport_wskazuje_procedure_i_wstrzymania` | `reports/plan_v2.md` zawiera `PRC-CH-001`, sekcję WSTRZYMANE i każdą wstrzymaną partię; jest `plan_v2.json` |
| `test_k4_zgloszenie_szpitala_zmienia_przydzial_albo_ma_uzasadnienie` | 80 porcji suchej dla szpitala: wydane albo brak z kodem i opisem przyczyny |
| `test_k4_porownanie_wersji_z_powodem` | różnice v2 → v3, każda zmiana z powodem; to samo z `diff_plans(2, 3)` i w raporcie |
| `test_k5_brak_paliwa` | `BRAK_PALIWA`, brak kursu do sklepu |
| `test_k5_za_ciezki_ladunek_nie_przekracza_ladownosci` | żaden kurs ponad ładowność (v1–v3); woda ~1380 kg dzielona na ≥ 2 kursy V2 (1200 kg) |
| `test_k5_brak_trasy_niepotwierdzone` | szkoła: „nie potwierdzono” i brak z `BRAK_TRASY`, bez kursu |
| `test_k5_powtorzony_zapis_niczego_nie_dubluje` | ponowny zapis zgłoszenia i awarii z tym samym kluczem: `duplicate`, ten sam rekord, w bazie po jednym |
| `test_k5_suma_wydan_nie_wieksza_niz_dostepny_zapas` | dla każdej partii suma wydań ≤ stan − rezerwacje (v1–v3), plan bez naruszeń |
| `test_k5_zapis_planu_nie_zmienia_stanu_magazynu` | trzy zapisane wersje planu, stan partii bez zmian (8.6) |
| `test_agent_scenariusz_3_4_z_atrapa_modelu` | to samo przez pętlę agenta z atrapą modelu: polecenie 1 → v1 z wstrzymaniami i procedurą; polecenie 2 → pytanie o termin; „dziś do 18:00” → zgłoszenie, v2, różnice |

## Rodzaje testów

| Rodzaj | Co | Gdzie |
|---|---|---|
| **Wykonane, bez modelu** (deterministyczne, w `pytest`) | silnik, dane, import, procedury, wersje, raport, zdarzenia, czarna skrzynka, akceptacja, złote przypadki, ACP przez stdio (pytanie o procedurę obsługuje kod) | `tests/test_{allocation,availability,versions,report,zdarzenia,czarna_skrzynka,import,dane_demo,procedury,kontrakt,akceptacja,zlote_przypadki,acp_server,acp_smoke}.py` |
| **Z atrapą modelu** (w `pytest`, bez Ollamy) | pętla agenta, strażnik liczb i źródeł, most ACP, zgoda operatora, ocena wyników | `tests/test_{petla_agenta,straznik,acp_bridge,zgoda_operatora,eval_agent,bench_models}.py` |
| **Z prawdziwym modelem** (poza `pytest`, wymaga Ollamy) | scenariusz offline, ewaluacja na złotych przypadkach, benchmark modeli, ACP z modelem | `scripts/offline_e2e.py`, `scripts/eval_agent.py` (`docs/AI.md`), `scripts/bench_models.py`, `scripts/acp_smoke.py --prompt …` |
| **Wymagające IDE** (ręcznie, w JetBrains Air) | widoczność agenta, karty narzędzi, klikalne źródła, plan 4.2, prośba o zgodę i odrzucenie | `docs/ACP.md` (opis, co widać), zrzuty `docs/img/acp-air-*.png` |


## Kryterium odbioru 1: działa w pełni offline (T24)

Uruchomienie: `python scripts/offline_e2e.py` przy **wyłączonym Wi-Fi**. Skrypt przechodzi cały scenariusz 3.4 na
tymczasowych bazach demo (prawdziwa `var/foodops.db` zostaje nietknięta) i zapisuje tabelę do `var/offline_e2e.md`.
Kod 0 = wszystkie punkty OK.

**Przebieg 2026-12-05, ok. 23:25**, laptop demo (Windows 11, Ryzen 7 7840HS, RTX 4060 Laptop, 15 GB RAM),
`qwen3:4b-instruct` w Ollamie, Wi-Fi wyłączone: **12/12 OK**.

| Test | Oczekiwane | Jest | OK? |
|---|---|---|---|
| Brak internetu | brak połączenia z 1.1.1.1, 8.8.8.8, github.com | żaden publiczny adres nieosiągalny | ✅ |
| Lokalny model (Ollama 127.0.0.1) | `qwen3:4b-instruct` na liście modeli | jest (oraz modele z benchmarku T03) | ✅ |
| Polecenie 1: model wywołał narzędzia | `record_event` + `compute_plan` (+ `save_plan`) w dzienniku | `record_event`, `compute_plan`, `save_plan`; 7 wpisów agenta w `audit_log` | ✅ |
| Polecenie 1: awaria CH-02 i plan | 1 zdarzenie, partie z CH-02 wstrzymane i niewydawane, plan v1 | 1 zdarzenie CH-02; 7 partii wstrzymanych; 0 wydań z CH-02; plan v1 | ✅ |
| Polecenie 2: pytanie o brakujący termin | agent pyta o termin, nic nie zapisuje | „Brakuje danych: termin dostawy. Podaj termin dostawy…”; nic nie zapisano | ✅ |
| Polecenie 2 + „dziś do 18:00” | zgłoszenie szpitala zapisane, plan v2, różnice v1→v2 | zgłoszenie 80 porcji zapisane; plan v2; różnice są | ✅ |
| Czas odpowiedzi agenta | każda tura < 60 s | 4,0 s; 2,4 s; 4,2 s | ✅ |
| Połączenia sieciowe w trakcie pracy | tylko 127.0.0.1 (agent ↔ Ollama) | 18 próbek `netstat`, żadnego połączenia poza 127.0.0.1 | ✅ |
| Zabicie procesu w połowie i restart | baza cała, ponowienie nie dubluje awarii, plan działa | zabity po zapisie awarii, w trakcie planu; `integrity_check` ok; po ponowieniu nadal 1 zdarzenie; plan po restarcie działa | ✅ |
| Ollama niedostępna: scenariusz w CLI | `awaria`, `plan --zapisz`, `zgloszenie`, `plan --zapisz`, `roznice 1 2`, `procedura`: kod 0 | wszystkie kod 0; plan v2 i różnice są | ✅ |
| Ollama niedostępna: `zapytaj` | czytelny komunikat z podpowiedzią CLI, bez wyjątku | „Ollama: próba 2 nieudana…” + „Bez modelu ten sam plan dają komendy: python -m foodops.cli plan…” | ✅ |
| ACP przez skrypt startowy, z modelem | kod 0: `tool_call`, `end_turn`, stdout tylko JSON-RPC | `ACP smoke: OK` | ✅ |

**Uwagi i ograniczenia:**
- „Ollama niedostępna” symulujemy adresem `OLLAMA_HOST=http://127.0.0.1:9` (nic tam nie słucha), zamiast
  zatrzymywać usługę Ollamy: efekt dla programu jest ten sam (brak połączenia).
- Połączenia sprawdzamy na Windowsie przez `netstat -ano` (odpowiednik `lsof -i -P` z treści zadania; na
  macOS/Linux skrypt używa `lsof`), dla procesów Pythona i Ollamy, co 0,5 s w trakcie pracy agenta.
- Ten przebieg wykrył błąd: po pytaniu o termin dopowiedzenie „dziś do 18:00” nie zapisywało zgłoszenia, bo
  strażnik T20 sprawdzał wartości tylko w bieżącym poleceniu. Poprawione w T24 (strażnik bierze też wcześniejsze
  polecenia operatora z rozmowy), test w `tests/test_straznik.py`.
- W Air scenariusz sprawdziliśmy z internetem (T10, T12: zrzuty w `docs/img/`); bez internetu przez ACP przechodzi
  `acp_smoke.py` z modelem (ostatni wiersz tabeli), czyli ten sam proces, który uruchamia Air.
