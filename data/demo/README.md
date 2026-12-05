# Dane demo: ostatni eksport WMS magazynu „Północ” (DEMO)

**Wszystkie dane są fikcyjne** (`demo: true` w `meta.yaml`, „DEMO” w nazwach magazynu i odbiorców). Nie opisują żadnej prawdziwej firmy, placówki ani osoby. Format plików: `MASTER_PROMPT.md` 6.6, pola: kontrakt `foodops/domain/models.py`.

## Scenariusz zdaniami

Sobota 5.12.2026, popołudnie po burzy. Magazyn traci internet i połączenie z centralnym systemem. Ostatni eksport stanów jest z **13:45**, a czas planu to **14:32** (`FOODOPS_NOW`, 47 minut później). Horyzont planu: 12 godzin, do 02:32.

Około 12:50 w chłodni **CH-02** staje agregat. Temperatura powoli rośnie: 2,9 °C (12:00) → 3,9 °C (13:40). Czujnik przestał wysyłać odczyty po 13:15, więc ostatnie dwa pomiary są **ręczne**. W chwili eksportu temperatura jest jeszcze w zakresie 0–4 °C, dlatego **plan bazowy wydaje partie z CH-02**. Dopiero gdy operatorka zgłosi awarię (polecenie 1), wszystkie partie z CH-02 zostaną wstrzymane do oceny (`PRC-CH-001` §3) i plan się zmieni.

W magazynie jest 30 produktów (sucha, chłodzona, mrożona) w 38 partiach, w strefach `CH-01`, `CH-02`, `MR-01` (mroźnia) i `SUCHY`. Są dwa pojazdy: **V1 z chłodnią** (600 kg) i **V2 bez chłodzenia** (1200 kg, dostępny 15:00–23:00). Pięciu odbiorców ma 11 zgłoszeń z terminami w horyzoncie.

## Przypadki zaszyte w danych

| Przypadek | Gdzie w danych | Czego się spodziewamy |
|---|---|---|
| Partie w CH-02 (awaria) | `L-SER-0207` ser żółty 24 op. (CH-02/R01), `L-JOG-0405`, `L-MLE-0416`, `L-TWA-0431`, `L-KEF-0450`, `L-WED-0461`, `L-SMI-0490` | po awarii `WSTRZYMANA_AWARIA` z pomiarami i `PRC-CH-001` |
| FEFO z CH-02 do CH-01 | jogurt: `L-JOG-0405` (CH-02, termin 9.12) i `L-JOG-0412` (CH-01/R03, 12.12) | plan bazowy bierze najpierw CH-02, po awarii cały przydział z `L-JOG-0412` |
| Brak zapasu po awarii | ser dla szpitala (Z-002, 10 op.): poza CH-02 tylko 6 op. (`L-SER-0211`) | po awarii brak 4 op., `BRAK_ZAPASU` |
| Rezerwacja i brak zapasu | mleko 2%: `L-MLE-0415` (48 l) w całości zarezerwowane (RES-001) | DPS (Z-004, 30 l): w planie bazowym 20 l z CH-02, po awarii 0 l, `BRAK_ZAPASU` |
| Rezerwacje częściowe | RES-002 (zupa, 4 z 10 szt.), RES-003 (kurczak, 5 z 25 op.) | dostępne = stan − rezerwacje |
| Partia przeterminowana | `L-KRY-0101` konserwa rybna, termin 3.12, w WMS wciąż `available` | silnik wyklucza ją po dacie: `PRZETERMINOWANA` |
| Brakująca trasa | Szkoła Podstawowa nr 3 (`R-SZK`) nie ma trasy w `routes.csv` | kurs „nie potwierdzono”, `BRAK_TRASY` |
| Za ciężki ładunek | Bank Żywności: 150 zgrzewek wody (Z-009) = 1380 kg > 1200 kg (V2) | podział na kolejny kurs albo brak `PRZEKROCZONA_LADOWNOSC` |
| Brak paliwa | V1: 34 l, rezerwa 8 l; kursy do szpitala (12 km), DPS (18 km) i sklepu (85 km) to razem 32,2 l > 26 l | sklep (najniższy priorytet) bez kursu: `BRAK_PALIWA` |
| Towar chłodzony i mrożony | tylko V1 ma chłodnię | chłodzone i mrożone tylko V1 (`BRAK_POJAZDU_CHLODZONEGO` przy braku) |
| Remis priorytetów | szkoła i bank mają priorytet 3 | rozstrzyga wcześniejszy termin (szkoła 19:30, bank 21:00) |
| Polecenie 2: szpital +80 porcji suchych | porcje suche: 380 dostępne, zgłoszenia grupowe 320 (szkoła 120 + bank 200) | po +80 traci bank (niższy priorytet, późniejszy termin): przy wydawaniu całych opakowań (założenie 6) brakuje mu ok. 26 porcji |

## Pliki

| Plik | Zawartość |
|---|---|
| `meta.yaml` | czas eksportu, magazyn, `demo: true` |
| `products.csv` | 30 produktów: grupa, jednostka, masa, porcje w jednostce, zakres temperatur, wymóg przewozu |
| `zones.csv`, `locations.csv` | strefy z zakresami temperatur i regały |
| `lots.csv` | 38 partii: ilość, termin przydatności, lokalizacja, status |
| `reservations.csv` | 3 rezerwacje |
| `temperatures.csv` | pomiary CH-01, CH-02 (rośnie) i MR-01 do 13:40 |
| `recipients.yaml` | 5 odbiorców z priorytetami i trasami |
| `requests.yaml` | 11 zgłoszeń z ilością, jednostką i terminem |
| `vehicles.yaml` | V1 (chłodnia) i V2 |
| `routes.csv` | lokalny wykaz tras (stan na 30.11.2026), bez trasy do szkoły |

Puste pole w CSV oznacza brak wartości. Pola `from` w trasach nie zmieniamy (w kodzie to `Route.from_`).

## Sprawdzenie

```bash
python -m pytest -q tests/test_dane_demo.py
```

Test waliduje każdy plik modelami z kontraktu (błąd podaje plik i wiersz), sprawdza powiązania między plikami i obecność każdego przypadku z tabeli, a na koniec wczytuje całość loaderem z T13 do tymczasowej bazy. Wczytanie do bazy roboczej: `python scripts/reset_demo.py`.
