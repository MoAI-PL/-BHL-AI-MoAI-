# Drugi magazyn demo: „Południe” w obcym formacie eksportu (T39)

**Wszystkie dane są fikcyjne** (`demo: true` w `meta.yaml`, „DEMO” w nazwach odbiorców). Nie opisują żadnej prawdziwej firmy, placówki ani osoby.

Ten folder pokazuje, że Offline FoodOps wczytuje eksport z **innego WMS-a bez zmian w kodzie**. Pliki mają inne nazwy (`PARTIE_STAN.csv` zamiast `lots.csv`), inne kolumny (`NR_PARTII`, `DATA_WAZN`), inne statusy (`DOSTEPNA`, `BLOKADA`), daty `DD.MM.RRRR` i wszystko w CSV. Tłumaczy je `mapowanie.yaml` (format z T38), a nie programista.

```bash
python scripts/reset_demo.py --source data/magazyny/poludnie
```

## Czym różni się od „Północy”

| | Północ (`data/demo`) | Południe (ten folder) |
|---|---|---|
| Strefy | 2 chłodnie, mroźnia, suchy | chłodnia `CHL-A`, **2 mroźnie** `MRZ-1`, `MRZ-2`, suchy `SKL-S` |
| Pojazdy | V1 chłodnia 600 kg, V2 1200 kg | P1 chłodnia 800 kg, P2 1000 kg, **P3 bez podanej ładowności** |
| Odbiorcy | szpital, DPS, szkoła, bank, sklep | hospicjum, jadłodajnia, schronisko, gminny punkt pomocy |
| Pliki | nasz format (6.6) | obce nazwy i kolumny, wszystko CSV, daty `DD.MM.RRRR` |
| Eksport | 13:45 | 13:50 (ten sam czas planu 14:32, `.env`) |

## Przypadki zaszyte w danych

| Przypadek | Gdzie | Czego się spodziewamy |
|---|---|---|
| Mroźnia się ogrzewa | `MRZ-2`: −20,8 → −18,4 °C, ostatnie dwa pomiary ręczne | lody (`PD-0013`, wymagają ≤ −20 °C) wyłączone: `WARUNKI_PRZECHOWYWANIA`; po zgłoszeniu awarii `MRZ-2` wstrzymane wszystkie partie z tej strefy |
| Awaria `MRZ-2` (polecenie operatora) | pierogi `PD-0011` (MRZ-2) i `PD-0010` (MRZ-1); brokuły tylko w MRZ-2 | pierogi dla hospicjum z `PD-0010`, brokuły dla jadłodajni (`ZM-104`): `BRAK_ZAPASU` |
| Partia zablokowana w WMS | `PD-0009` parówki, `BLOKADA` / `TEMP` | wstrzymana, `WARUNKI_PRZECHOWYWANIA` |
| Partia przeterminowana | `PD-0005` fasola, termin 01.12.2026, w WMS `DOSTEPNA` | `PRZETERMINOWANA` |
| Rezerwacje | `RZ-01` mleko (12 z 48 l), `RZ-02` pierogi (10 z 40) | dostępne = stan − rezerwacje |
| Brak trasy | schronisko `O-SCH` bez trasy w `TRASY.csv` | „nie potwierdzono”, `BRAK_TRASY` |
| Pojazd bez parametru | `P3` bez ładowności | silnik go nie używa bez zgadywania |
| Zgłoszenia grupowe | `ZM-103` 150 porcji suchych, `ZM-106` 60 porcji mrożonych | porcje przeliczone przez `PORCJE_NA_JM` |

## Pliki

| Plik eksportu | Nasz odpowiednik | Rekordów |
|---|---|---|
| `ARTYKULY.csv` | `products.csv` | 12 |
| `STREFY.csv`, `MIEJSCA.csv` | `zones.csv`, `locations.csv` | 4, 8 |
| `PARTIE_STAN.csv` | `lots.csv` | 15 |
| `REZERWACJE.csv` | `reservations.csv` | 2 |
| `ODCZYTY_TEMP.csv` | `temperatures.csv` | 8 |
| `ODBIORCY.csv` | `recipients.yaml` | 4 |
| `ZAMOWIENIA.csv` | `requests.yaml` | 6 |
| `FLOTA.csv` | `vehicles.yaml` | 3 |
| `TRASY.csv` | `routes.csv` | 3 |
| `meta.yaml` | `meta.yaml` + `procedura_awarii_chlodni` (T38) | 1 |
| `mapowanie.yaml` | pliki, kolumny, wartości (osobno dla każdego pliku), formaty dat | |

## Jak import czyta ten folder (T38)

- `mapowanie.yaml`: `pliki` (nasza nazwa → plik eksportu), `kolumny` i `wartosci` osobno dla każdego pliku, `format_daty` (pola z samą datą) i `format_daty_godziny` (pola z godziną; domyślnie `format_daty` + ` %H:%M`).
- `wartosci` są osobno dla każdego pliku, bo to samo pole może znaczyć co innego: `source` w odczytach temperatur to `AUTO`/`RECZNY`, a w trasach opis wykazu, którego nie tłumaczymy.
- Format pliku wynika z rozszerzenia pliku eksportu, więc odbiorcy, zgłoszenia i pojazdy mogą przyjść w CSV.
- `meta.yaml`: `procedura_awarii_chlodni` (procedura cytowana przy wstrzymaniu po awarii strefy) i `magazyn_id` (skąd wychodzą trasy, tu `MAG-PD`). Bez tych kluczy silnik używa wartości „Północy” (`PRC-CH-001 v1.2 §3.1`, `MAG-PN`).
- Nieznana kolumna, wartość albo data w złym formacie przerywa import z nazwą pliku i numerem wiersza; baza zostaje bez zmian.

Sprawdzenie: `python -m pytest -q tests/test_mapowanie_importu.py`.
