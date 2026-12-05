# Jak podłączyć nowy magazyn (T38–T40)

Offline FoodOps nie jest napisany pod jeden magazyn. Ten sam silnik, CLI i agent liczą plan dla dowolnego magazynu, którego eksport da się opisać plikiem `mapowanie.yaml`. Nie trzeba zmieniać kodu.

Przykład: `data/demo` („Północ”, nasz format) i `data/magazyny/poludnie` („Południe”, eksport z innego WMS-a). Oba są fikcyjne (DEMO).

## Kroki

1. **Załóż folder** magazynu, np. `data/magazyny/<nazwa>/`, i wrzuć do niego **ostatni eksport z WMS** tak, jak go system wypluwa (CSV albo YAML, dowolne nazwy plików i kolumn).
2. **Dopisz `meta.yaml`:**
   ```yaml
   export_ts: 2026-12-05T13:50:00          # czas eksportu
   warehouse: Magazyn „Południe” (DEMO)
   demo: true
   procedura_awarii_chlodni: PRC-CH-001 v1.2 §3.1   # cytowana przy wstrzymaniu partii po awarii strefy
   magazyn_id: MAG-PD                               # skąd wychodzą trasy (kolumna „skąd” w wykazie tras)
   ```
   Bez dwóch ostatnich kluczy obowiązują wartości „Północy” (`PRC-CH-001 v1.2 §3.1`, `MAG-PN`).
3. **Napisz `mapowanie.yaml`**, czyli słownik „nasze → ich”:
   ```yaml
   pliki:                      # nasz plik -> plik eksportu
     lots.csv: PARTIE_STAN.csv
   kolumny:                    # osobno dla każdego pliku: nasze pole -> kolumna eksportu
     lots.csv: {lot_id: NR_PARTII, best_before: DATA_WAZN, status: STATUS_PARTII}
   wartosci:                   # osobno dla każdego pliku: wartość eksportu -> nasza wartość
     lots.csv:
       status: {DOSTEPNA: available, BLOKADA: held, PRZETERM: expired}
   format_daty: "%d.%m.%Y"               # pola z samą datą
   format_daty_godziny: "%d.%m.%Y %H:%M" # pola z godziną (domyślnie format_daty + " %H:%M")
   ```
   Nasze nazwy plików i pól: `data/demo/README.md` i `foodops/domain/models.py`. Plik, którego nie ma w `pliki`, czytamy pod naszą nazwą. Pełny przykład: `data/magazyny/poludnie/mapowanie.yaml`.
4. **Procedury:** magazyn korzysta ze wspólnych procedur w `data/procedures/`. Własną procedurę awarii chłodni dodaj tam jako plik Markdown z identyfikatorem i wersją, a jej odwołanie wpisz w `procedura_awarii_chlodni`.
5. **Wczytaj i sprawdź:**
   ```bash
   python -m foodops.cli reset --source data/magazyny/<nazwa>
   python -m foodops.cli plan
   ```
   Agent (CLI `zapytaj` i Air) działa od razu na wczytanych danych: katalog stref, odbiorców i pojazdów bierze z bazy.

## Gdy coś się nie zgadza

Import sprawdza każdy wiersz przed zapisem. Przy błędzie nic nie zmienia w bazie i mówi, gdzie szukać:

- `PARTIE_STAN.csv, wiersz 1: nieznana kolumna STATUS_WMS (brak w mapowanie.yaml)`
- `PARTIE_STAN.csv, wiersz 7: nieznana wartość 'ZABLOKOWANA' w polu status (brak w mapowanie.yaml)`
- `PARTIE_STAN.csv, wiersz 3: best_before '2026/12/20' nie pasuje do formatu '%d.%m.%Y'`

Wystarczy dopisać brakującą kolumnę lub wartość do `mapowanie.yaml` i powtórzyć `reset`.

## Jak to sprawdzamy

- `tests/test_mapowanie_importu.py`: `data/demo` przepisane na obcy format i wczytane przez mapowanie daje w bazie dokładnie to samo co nasz format; błędy z plikiem i wierszem.
- `tests/test_nowy_magazyn.py`: dla obu magazynów `reset --source` i `plan` w CLI oraz agent (awaria strefy, plan, wstrzymania z procedurą) bez zmiany kodu.
- Ręcznie na laptopie demo (qwen3:4b-instruct): `zapytaj "Zgłoś awarię mroźni MRZ-2 i przelicz plan."` na „Południu” zapisuje awarię, plan v1 i wstrzymuje cztery partie z `PRC-CH-001`.

## Na slajd (T29)

**Jedno zdanie:** Nowy magazyn podłączamy plikiem z mapowaniem, nie programowaniem: ten sam silnik i agent liczą plan dla „Północy” i „Południa”, choć ich systemy eksportują dane zupełnie inaczej.

- Każdy WMS eksportuje inaczej: inne pliki, kolumny, statusy i daty.
- `mapowanie.yaml` tłumaczy eksport na nasz format, zanim cokolwiek trafi do bazy.
- Błąd w danych → komunikat z nazwą pliku i numerem wiersza, baza bez zmian.
- Procedura awarii i magazyn startowy w `meta.yaml`, nie w kodzie.
- Sprawdzone testem: obcy format daje w bazie dokładnie to samo co nasz.
