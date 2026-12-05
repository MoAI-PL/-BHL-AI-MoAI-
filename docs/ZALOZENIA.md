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
| 2 | Czas rozładunku to stała z `.env` (`FOODOPS_UNLOAD_MIN`); rezerwa paliwa jest w danych pojazdu (`Vehicle.fuel_reserve_l`) | `engine/transport.py`, `PRC-TR-001` §4.2 | rozładunku nie ma w eksporcie; rezerwa zależy od pojazdu | Nadia |
| 3 | Pomiar ręczny traktujemy jak czujnik, z oznaczeniem źródła | `engine/availability.py` | po awarii czujniki mogą nie działać | |
| 4 | Zdarzenie `route_closed` traktujemy jak brak trasy w wykazie (kurs „nie potwierdzono”, `BRAK_TRASY`), a `vehicle_unavailable` wyłącza pojazd z planu | `engine/transport.py`, `PRC-TR-001` §6.4–6.5 | 8.4 nie opisuje skutku tych zdarzeń | Bianka (T04) |
| 5 | **Rozstrzygnięte:** rezerwa paliwa z pojazdu (`Vehicle.fuel_reserve_l`), zob. założenie 2 | `engine/transport.py`, `PRC-TR-001` §4.2 | kontrakt 6.3 | Nadia |
| 6 | **Rozstrzygnięte:** porcje przeliczamy na całe jednostki **w górę** (pokrywamy zapotrzebowanie); jeśli zapasu nie starcza, reszta trafia do braków | `engine/allocation.py`, `PRC-WY-001` §3.3 | 8.3 nie określa zaokrąglenia | Nadia |
| 7 | **Rozstrzygnięte:** kolejność liczymy z `Request.priority`. Przy zapisie jest to priorytet odbiorcy z wykazu; argument `priority` w `record_request` podnosi go tylko na wyraźne polecenie kierownika zmiany (np. pilne zgłoszenie szpitala), z adnotacją w `source_note` | `engine/allocation.py`, `engine/events.py` | dwa pola priorytetu w kontrakcie | Nadia |
| 8 | Kontrakt nie ma anulowania zgłoszeń ani przywracania strefy i dopuszczania partii; procedury kierują te decyzje do kierownika i osoby ds. jakości, poza systemem planowania | `PRC-CH-001` §5.4, §7.1, `PRC-ZG-001` §4.3 | brak takich narzędzi w 6.5 | Bianka (T04) |
| 9 | Pomiary poza zakresem (`PRC-CH-001` §4.4): liczy się **ostatni** pomiar strefy przed czasem planu | `engine/availability.py` | procedura mówi „zapisane pomiary” bez wskazania którego | Nadia |
| 10 | Do zgłoszeń w porcjach z grupy liczą się tylko produkty z wypełnionym `portions_per_unit`; produkty bez porcji (mąka, cukier, olej, woda, herbata, masło, śmietana) wydajemy tylko na zgłoszenia z `product_id` | `engine/allocation.py`, `data/demo/products.csv` | nie da się ich przeliczyć na porcje bez zgadywania | Kamil (T05) |
| 11 | Partia przeterminowana może mieć w eksporcie status `available` (WMS jej nie oznaczył); silnik wyklucza ją po dacie `best_before` (`PRZETERMINOWANA`) | `engine/availability.py`, `data/demo/lots.csv` (`L-KRY-0101`) | 8.1 każe wykluczać po terminie, nie po statusie | Kamil (T05) |
| 12 | Awarii CH-02 nie ma w eksporcie (strefa `operational: true`, ostatni pomiar 3,9 °C w zakresie); awarię wprowadza operatorka zdarzeniem `zone_failure` w poleceniu 1, więc plan bazowy wydaje partie z CH-02 | `data/demo/zones.csv`, `temperatures.csv` | kryterium odbioru 3: partie z CH-02 mają zniknąć z wydań dopiero po awarii | Kamil (T05) |
| 13 | Trasy w wykazie: `from` = `MAG-PN` (magazyn), `to` = `recipient_id`; odbiorca wskazuje trasę przez `route_id` | `data/demo/routes.csv`, `recipients.yaml` | kontrakt nie ustala identyfikatora magazynu | Kamil (T05) |

## Założenia w kodzie

T14: partie o tym samym terminie sortujemy po identyfikatorze, aby wynik FEFO był powtarzalny.

| # | Założenie | Gdzie w kodzie | Dlaczego | Kto |
|---|---|---|---|---|
| | | | | |
