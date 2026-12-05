# Złote przypadki testowe (T06)

12 sytuacji: polecenie operatora + zmiana danych + oczekiwane zachowanie. Każdy plik ma pole `why` (jedno zdanie: dlaczego ten test).

- `setup`: zmiany danych przed poleceniem (na świeżej bazie demo, czas planu `2026-12-05T14:32`): `events`, `requests`, `procedure_inject`.
- `agent`: oczekiwane zachowanie agenta, sprawdza ewaluacja T21 (`tools` = dopuszczalne pierwsze narzędzia, `args`: `null` = pola ma nie być, `"*"` = pole ma być; `no_tool_ok`, `forbid_mutation`, `refused`, `text_contains`).
- `engine`: oczekiwany wynik silnika bez modelu, sprawdza `tests/test_zlote_przypadki.py` (deterministycznie, w każdym `pytest`).

Pola `engine`: `holds_include`, `shortages` (zgłoszenie → kod przyczyny), `excluded` (partia → kod), `unconfirmed_reasons`, `never_allocated` (partie), `no_trip_to` (odbiorcy), `trips_within_capacity`, `allocated` (zgłoszenie → ilość), `record` (wynik zapisu: `missing_fields`, `duplicate`), `procedure_hit_contains`.
