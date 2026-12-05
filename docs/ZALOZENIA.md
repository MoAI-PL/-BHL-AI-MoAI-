# Założenia i pytania do mentorów

Każde założenie w kodzie oznaczamy komentarzem `# ZAŁOŻENIE:` i dopisujemy tutaj. Pytania zanosimy mentorom (T07), odpowiedzi wpisujemy pod pytaniem i ogłaszamy zespołowi.

## Pytania do mentorów (T07)

| # | Pytanie | Do kogo | Odpowiedź | Kto zapytał, kiedy |
|---|---|---|---|---|
| 1 | Jaka wersja JetBrains IDE / Air jest na sali i jaki jest aktualny format `~/.jetbrains/acp.json`? | mentor JetBrains | | |
| 2 | Czy jury testuje na naszym laptopie, czy na swoim (czy ma Ollamę i model)? | mentor JetBrains | | |
| 3 | Czy MCP jest oczekiwane, czy tylko mile widziane? | mentor JetBrains | | |
| 4 | Czy fikcyjne dane demo (eksport WMS, procedury) wystarczą jako „zbiór danych” do dokumentacji? | organizatorzy | | |
| 5 | Czy preeliminacje (12:00–13:00) odbywają się przy stanowisku, czy tylko na podstawie prezentacji i kodu? | organizatorzy | | |

## Założenia planowania (MASTER_PROMPT 8.10)

| # | Założenie | Gdzie w kodzie | Dlaczego | Kto |
|---|---|---|---|---|
| 1 | Zgłoszenia w porcjach z grupy produktów przeliczamy przez `portions_per_unit` i wydajemy całe jednostki (FEFO w całej grupie) | `engine/allocation.py` | scenariusz mówi o „80 porcjach żywności suchej” | |
| 2 | Czas rozładunku i rezerwa paliwa to stałe z `.env` | `engine/transport.py` | brak danych w eksporcie | |
| 3 | Pomiar ręczny traktujemy jak czujnik, z oznaczeniem źródła | `engine/availability.py` | po awarii czujniki mogą nie działać | |
| 4 | Zdarzenie `route_closed` traktujemy jak brak trasy w wykazie (kurs „nie potwierdzono”, `BRAK_TRASY`), a `vehicle_unavailable` wyłącza pojazd z planu | `engine/transport.py`, `PRC-TR-001` §6.4–6.5 | 8.4 nie opisuje skutku tych zdarzeń | Bianka (T04) |
| 5 | **Do ustalenia (T02/T15):** rezerwa paliwa jest w modelu danych przy pojeździe (`Vehicle.fuel_reserve_l`), a założenie 2 mówi o stałej z `.env`. Procedury przyjmują wartość z pojazdu | `engine/transport.py`, `PRC-TR-001` §4.2 | sprzeczność między 6.3 a założeniem 2 | Bianka (T04) |
| 6 | **Do ustalenia (T15):** kierunek zaokrąglenia przy przeliczaniu porcji na całe jednostki (w górę czy w dół); `PRC-WY-001` §3.3 mówi tylko „całe jednostki” | `engine/allocation.py` | 8.3 nie określa zaokrąglenia | Bianka (T04) |
| 7 | **Do ustalenia (T15):** kolejność zgłoszeń liczymy z priorytetu odbiorcy (8.3, `PRC-WY-001` §3.1); nie wiadomo, do czego służy opcjonalne `priority` w zgłoszeniu (6.5 `record_request`) | `engine/allocation.py` | dwa pola priorytetu w kontrakcie | Bianka (T04) |
| 8 | Kontrakt nie ma anulowania zgłoszeń ani przywracania strefy i dopuszczania partii; procedury kierują te decyzje do kierownika i osoby ds. jakości, poza systemem planowania | `PRC-CH-001` §5.4, §7.1, `PRC-ZG-001` §4.3 | brak takich narzędzi w 6.5 | Bianka (T04) |

## Założenia w kodzie

| # | Założenie | Gdzie w kodzie | Dlaczego | Kto |
|---|---|---|---|---|
| | | | | |
