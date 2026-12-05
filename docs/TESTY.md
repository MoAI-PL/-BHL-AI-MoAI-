# Testy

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
