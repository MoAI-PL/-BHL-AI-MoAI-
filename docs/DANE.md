# Dane: opis wykorzystanego zbioru danych (T26)

Dokument wymagany przez organizatorów: jakie dane wykorzystuje Offline FoodOps, co jest fikcyjne, jak dane powstały, na jakich publicznych wzorcach się opierają (z licencjami) oraz jaki model i jakie biblioteki działają w projekcie.

## W skrócie

- **Wszystkie dane operacyjne są fikcyjne (DEMO)** i powstały na hackathonie. Opisują wymyślony Magazyn „Północ” i wymyślonych odbiorców. Nie zawierają danych osobowych ani danych żadnej prawdziwej firmy czy placówki.
- **Procedury magazynowe są naszym własnym tekstem DEMO.** Wzorowaliśmy je na publicznych przepisach UE i PL oraz na wytycznych (lista z licencjami niżej). Niczego z nich nie skopiowaliśmy.
- **Model językowy:** `qwen3:4b-instruct` (Apache-2.0), uruchamiany lokalnie przez Ollamę, bez internetu. Model niczego nie liczy, liczy deterministyczny silnik (`foodops/engine`).

## 1. Zbiór danych demo (`data/demo/`)

Fikcyjny „ostatni eksport WMS” magazynu żywności w dniu awarii łączności (sobota 5.12.2026, eksport 13:45, czas planu 14:32). Format plików: `MASTER_PROMPT.md` 6.6. Pola i typy: kontrakt `foodops/domain/models.py`. Wczytuje je `python scripts/reset_demo.py` do lokalnej bazy SQLite (`var/foodops.db`, poza gitem).

Pokaz na żywo w innym dniu: w `.env` ustaw `FOODOPS_NOW=2026-12-06T10:32:00` i `FOODOPS_DEMO_SHIFT_H=20`, potem `python scripts/reset_demo.py`. Pliki zostają bez zmian, a do bazy trafiają czasy przesunięte o 20 h (daty ważności o 1 dzień), więc plan jest taki sam, tylko o innych godzinach. Testy zawsze liczą na 5.12, 14:32 (`tests/conftest.py`).

| Plik | Zawartość | Rekordów |
|---|---|---|
| `meta.yaml` | czas eksportu, nazwa magazynu, znacznik `demo: true` | 1 |
| `products.csv` | produkty: grupa (sucha / chłodzona / mrożona), jednostka, masa jednostki, porcje w jednostce, zakres temperatur, wymagania przewozu | 30 |
| `zones.csv` | strefy: CH-01, CH-02 (chłodnie), MR-01 (mroźnia), SUCHY | 4 |
| `locations.csv` | regały w strefach | 15 |
| `lots.csv` | partie: ilość, termin przydatności, lokalizacja, status | 38 |
| `reservations.csv` | rezerwacje partii | 3 |
| `temperatures.csv` | pomiary temperatury (czujnik i pomiar ręczny); CH-02 rośnie 2,9 → 3,9 °C | 13 |
| `recipients.yaml` | odbiorcy z priorytetami: szpital, DPS, szkoła (punkt pomocy), bank żywności, sklep | 5 |
| `requests.yaml` | zgłoszenia z ilością i terminem | 11 |
| `vehicles.yaml` | pojazdy: V1 z chłodnią (600 kg), V2 bez chłodzenia (1200 kg); paliwo, rezerwa, spalanie, dostępność | 2 |
| `routes.csv` | lokalny wykaz tras (dystans, czas jazdy); jedna trasa **celowo brakuje** | 4 |

### Jak powstał

Dane ułożyliśmy ręcznie pod scenariusz z `MASTER_PROMPT.md` 3.4: awaria chłodni CH-02, brak internetu i nowe zgłoszenie szpitala. Wartości są wiarygodne, ale wymyślone:
- masy jednostkowe i porcje odpowiadają typowym opakowaniom detalicznym;
- zakresy temperatur odpowiadają wzorcom z procedur;
- dystanse i spalanie odpowiadają typowym dostawczakom.

W dane celowo wpisaliśmy **pułapki**, które agent i silnik muszą obsłużyć:
- partia przeterminowana;
- rezerwacja w całości;
- brak trasy do szkoły;
- za ciężki ładunek wody;
- za mało paliwa na kurs do sklepu z powrotem;
- remis priorytetów;
- towar chłodzony bez drugiego pojazdu z chłodnią.

Pełny opis scenariusza i tabela przypadków: `data/demo/README.md`. Założenia, w tym te o danych: `docs/ZALOZENIA.md`.

### Drugi magazyn demo w obcym formacie (`data/magazyny/poludnie/`, T39)

Fikcyjny Magazyn „Południe” (DEMO): chłodnia, dwie mroźnie i magazyn suchy, trzy pojazdy (jeden bez podanej ładowności), czterech odbiorców (hospicjum, jadłodajnia, schronisko, gminny punkt pomocy). Eksport celowo wygląda jak z innego WMS-a: inne nazwy plików (`PARTIE_STAN.csv`, `ZAMOWIENIA.csv`), inne kolumny, statusy `DOSTEPNA`/`BLOKADA`, daty `DD.MM.RRRR`, wszystko w CSV. Plik `mapowanie.yaml` (T38) tłumaczy go na nasz format przed walidacją, a `meta.yaml` podaje magazyn startowy tras i procedurę awarii chłodni, więc nowy magazyn podłącza się bez programowania: `python scripts/reset_demo.py --source data/magazyny/poludnie`. Przypadki w danych (ogrzewająca się mroźnia, partia zablokowana, przeterminowana, rezerwacje, brak trasy, pojazd bez parametru) i założenia dla importu: `data/magazyny/poludnie/README.md`.

### Jak sprawdzamy poprawność

- `tests/test_dane_demo.py`: spójność plików, np. każda partia ma istniejący produkt i lokalizację, a każdy odbiorca ma trasę albo świadomy jej brak. Test sprawdza też, że zbiór wczytuje prawdziwy loader T13.
- `tests/cases/*.yaml` i `tests/test_zlote_przypadki.py` (T06): 12 złotych przypadków z oczekiwanym wynikiem silnika na świeżej bazie demo.

### Oznaczenie DEMO

W `meta.yaml` jest `demo: true`, a magazyn i odbiorcy mają „DEMO” w nazwie. Plan (format 4.2) pokazuje znacznik DEMO, więc nikt nie pomyli danych pokazowych z prawdziwym stanem magazynu.

## 2. Procedury (`data/procedures/`)

Cztery fikcyjne procedury z identyfikatorem, wersją, datą i numerowanymi sekcjami (format 6.6):

| ID | Temat |
|---|---|
| `PRC-CH-001` | awaria chłodni: wstrzymanie partii, pomiary, kto dopuszcza do wydania, przewóz chłodzony |
| `PRC-WY-001` | wydania: rezerwacje, FEFO, częściowa realizacja, partie wyłączone |
| `PRC-TR-001` | transport: ładowność, paliwo z rezerwą, kurs z powrotem, warunki przewozu |
| `PRC-ZG-001` | przyjmowanie zgłoszeń offline: wymagane pola, potwierdzenie, priorytety |

Agent cytuje je z identyfikatorem, wersją, sekcją i linią pliku (wyszukiwanie T17, strażnik źródeł T20). Reguły w procedurach są celowo zgodne z regułami silnika (`MASTER_PROMPT.md` 8.1–8.8), więc procedura mówi to samo, co liczy kod.

### Publiczne wzorce i licencje

Pełna tabela źródeł z opisem, na czym się wzorowaliśmy i gdzie nasze zasady są ostrzejsze niż przepisy, jest w `data/procedures/ZRODLA.md`. W skrócie:

| Wzorzec | Licencja / status |
|---|---|
| Rozporządzenia (WE) 852/2004, 853/2004, 37/2005, (UE) 1169/2011, dyrektywa 89/108/EWG | akty prawne UE z EUR-Lex: ponowne wykorzystanie na zasadach EUR-Lex |
| Wytyczne UE w sprawie przekazywania żywności (2017/C 361/01) | dokument Komisji: decyzja Komisji 2011/833/UE o ponownym wykorzystywaniu dokumentów |
| Ustawa o bezpieczeństwie żywności i żywienia (2006) | polski akt prawny: nie jest przedmiotem prawa autorskiego (art. 4 pkt 1 ustawy o prawie autorskim) |
| Umowa ATP (UNECE, 1970), Codex Alimentarius CXC 1-1969 (FAO/WHO) | publiczne dokumenty organizacji międzynarodowych; korzystamy tylko z ogólnych zasad, bez kopiowania treści |
| FEFO / FIFO | ogólnie przyjęte praktyki magazynowe, nie konkretny dokument |

## 3. Model i biblioteki

| Składnik | Wersja | Licencja | Do czego |
|---|---|---|---|
| `qwen3:4b-instruct` (Qwen3 4B, Alibaba Cloud) | biblioteka Ollamy, Q4_K_M, ok. 2,5 GB | Apache-2.0 | wybór narzędzia i argumentów, krótkie zdania; wybór i benchmark: `docs/AI.md` |
| Ollama | 0.40.19 (lokalnie) | MIT | uruchomienie modelu offline |
| `ollama` (klient Python) | 0.6.5 | MIT | wywołania modelu |
| `agent-client-protocol` | 1.1.0 | Apache-2.0 | ACP po stdio (JetBrains Air) |
| `pydantic` | 2.14.4 | MIT | kontrakt danych, walidacja argumentów narzędzi |
| `pyyaml` | 6.0.4 | MIT | dane demo, procedury, przypadki testowe |
| `python-dotenv` | 1.2.4 | BSD-3-Clause | konfiguracja z `.env` |
| `pytest` | 9.2.0 | MIT | testy |
| SQLite (moduł `sqlite3` Pythona, FTS5) | z Pythona 3.12 | domena publiczna | lokalna baza i wyszukiwanie w procedurach |

Wszystkie licencje są permisywne (bez GPL). Model działa w całości na laptopie. Ani dane, ani polecenia operatora nie opuszczają komputera.

**Do porównania w benchmarku** (`docs/AI.md`, nieużywane w produkcie): `qwen3:4b`, `qwen3:8b` (Apache-2.0) i `qwen3.5:9b`.

## 4. Dlaczego nie użyliśmy przykładowych zbiorów z treści zadania

Treść zadania podaje przykładowe publiczne zbiory, m.in. `disaster-response-messages`, czyli wiadomości wysyłane podczas katastrof. Nie użyliśmy ich jako danych operacyjnych, bo:

1. **Nie zawierają tego, co planuje nasz system.** Brakuje w nich stanów magazynowych, partii z terminami, rezerwacji, pomiarów temperatury, pojazdów z ładownością i paliwem oraz wykazu tras. Plan wydań i dostaw potrzebuje dokładnie tych pól (kontrakt 6.3), a dopasowanie ich do wiadomości wymagałoby zmyślenia większości wartości.
2. **Scenariusz wymaga kontrolowanych pułapek.** Żeby sprawdzić, że silnik nie wyda partii przeterminowanej ani zarezerwowanej, nie przekroczy ładowności i paliwa i wstrzyma partie z awaryjnej chłodni, potrzebujemy danych, w których te przypadki na pewno są i mają znany poprawny wynik (testy T06).
3. **Prawdziwe wiadomości mogą zawierać dane osobowe** (imiona, miejsca, opisy sytuacji ludzi), a demo pokazujemy publicznie.
4. **Język i kontekst.** Operator pracuje po polsku, a procedury i polecenia są po polsku. Zbiory z treści zadania są w innym języku i w innym kontekście (pomoc humanitarna, nie magazyn żywności).

Zbiór `disaster-response-messages` mógłby posłużyć do oceny funkcji „analityk wiadomości” (T31, P1: chaotyczne wiadomości → propozycje zgłoszeń), ale tylko jako dane testowe, nie jako stan magazynu. Ta funkcja nie jest częścią wersji pokazowej.

## 5. Prawdziwe dane po hackathonie

Kod nie zakłada danych demo. Loader (T13) wczytuje każdy eksport w formacie 6.6, a eksport z innego WMS-a tłumaczy plik `mapowanie.yaml` w folderze magazynu (T38, przykład: `data/magazyny/poludnie/`), a reguły silnika i procedury są oddzielone od danych. Przejście na prawdziwy magazyn wymaga trzech rzeczy:
1. eksportu z WMS w tym formacie;
2. prawdziwych procedur w miejsce plików DEMO;
3. zdjęcia znacznika `demo: true`.

Wtedy do tego dokumentu trzeba dopisać źródło danych, jego właściciela i podstawę przetwarzania.
