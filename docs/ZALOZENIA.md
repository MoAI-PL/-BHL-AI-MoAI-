# Założenia i pytania do mentorów

Każde założenie w kodzie oznaczamy komentarzem `# ZAŁOŻENIE:` i dopisujemy tutaj. Pytania zanosimy mentorom (T08), odpowiedzi wpisujemy pod pytaniem i ogłaszamy zespołowi.

## Pytania do mentorów (T08)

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

## Założenia w kodzie

| # | Założenie | Gdzie w kodzie | Dlaczego | Kto |
|---|---|---|---|---|
| | | | | |
