---
id: PRC-CH-001
title: Awaria chłodni
version: "1.2"
valid_from: 2026-10-01
owner: Kierownik magazynu (DEMO)
demo: true
---

> **DEMO.** Procedura fikcyjna, przygotowana na potrzeby prototypu Offline FoodOps dla fikcyjnego Magazynu „Północ”. Oparta na publicznych wzorcach (zob. `ZRODLA.md`). Nie jest procedurą żadnego prawdziwego magazynu.

## 1. Zakres

### 1.1 Kiedy stosować
Procedurę stosuje się, gdy strefa chłodnicza (np. `CH-01`, `CH-02`) przestaje utrzymywać wymaganą temperaturę: awaria agregatu, brak zasilania, otwarte drzwi, alarm czujnika albo odczyt ręczny poza zakresem strefy.

### 1.2 Kogo dotyczy
Operatora magazynu lub kierownika zmiany (zgłoszenie awarii, wstrzymanie partii, pomiary) oraz uprawnioną osobę ds. jakości (decyzja o dalszym losie partii).

### 1.3 Zakresy temperatur (DEMO)
| Strefa / grupa | Wymagana temperatura przechowywania |
|---|---|
| chłodzona (`chlodzona`) | od 0 °C do +4 °C |
| mrożona (`mrozona`) | −18 °C lub niżej |
| sucha (`sucha`) | temperatura otoczenia, bez kontroli chłodniczej |

Jeśli produkt ma w danych własny zakres (`storage_temp_min_c`, `storage_temp_max_c`), obowiązuje zakres produktu.

## 2. Natychmiastowe działania

### 2.1 Zgłoszenie awarii
Operator niezwłocznie zapisuje zdarzenie awarii strefy (`zone_failure`) z identyfikatorem strefy, czasem stwierdzenia awarii i osobą zgłaszającą. Powtórne zgłoszenie tej samej awarii nie tworzy nowego zdarzenia (zob. `PRC-ZG-001` §4.2).

### 2.2 Ograniczenie strat
Drzwi strefy pozostają zamknięte, poza pomiarami i przenoszeniem towaru. Nie przenosi się partii do innej strefy bez zapisu, z której strefy i o której godzinie pochodzą.

### 2.3 Wstrzymanie wydań ze strefy
Od chwili zapisu awarii z tej strefy nie kompletuje się żadnych wydań. Zasady wstrzymania opisuje §3.

## 3. Wstrzymanie partii

### 3.1 Które partie
Po zapisaniu awarii strefy **wszystkie partie** znajdujące się w tej strefie otrzymują status **„wstrzymane do oceny”**, niezależnie od produktu, terminu przydatności i ostatniego odczytu temperatury. Kod przyczyny: `WSTRZYMANA_AWARIA`.

### 3.2 Skutek wstrzymania
Partia wstrzymana nie jest ujmowana w planie wydań ani na liście kompletacyjnej. Zgłoszenia, które miały być z niej zrealizowane, realizuje się z innych kwalifikujących się partii (zob. `PRC-WY-001` §3), a niepokryta ilość trafia do braków z przyczyną.

### 3.3 Oznaczenie fizyczne
Operator oznacza wstrzymane partie kartką „WSTRZYMANE DO OCENY – nie wydawać” z datą, godziną i podpisem.

### 3.4 Wstrzymanie nie zmienia stanu
Wstrzymanie nie jest wydaniem ani utylizacją: ilości partii w stanie magazynowym pozostają bez zmian.

## 4. Pomiary temperatury

### 4.1 Częstotliwość
W strefie objętej awarią temperaturę mierzy się co najmniej co 30 minut aż do decyzji z §5 albo do przywrócenia chłodzenia.

### 4.2 Pomiar ręczny
Gdy czujnik nie działa, wykonuje się pomiar ręczny skalibrowanym termometrem. Pomiar ręczny ma tę samą wagę co odczyt czujnika, ale zapisuje się go ze źródłem „pomiar ręczny”.

### 4.3 Zapis pomiaru
Każdy pomiar zawiera: strefę, czas, temperaturę w °C i źródło (`czujnik` / `pomiar ręczny`). Pomiarów nie poprawia się wstecz; błędny pomiar koryguje się nowym zapisem z adnotacją.

### 4.4 Pomiary poza zakresem w innych strefach
Partia z dowolnej strefy, dla której zapisane pomiary są poza zakresem przechowywania produktu, nie jest planowana do wydania. Kod przyczyny: `WARUNKI_PRZECHOWYWANIA`.

## 5. Decyzja o dopuszczeniu do wydania

### 5.1 Kto decyduje
O dopuszczeniu wstrzymanej partii do wydania, jej zniszczeniu lub innym przeznaczeniu decyduje **wyłącznie uprawniona osoba ds. jakości** (DEMO: specjalista ds. jakości Magazynu „Północ”, a w jego zastępstwie kierownik magazynu).

### 5.2 Czego nie robi operator ani system planowania
Operator ani system planowania (w tym agent Offline FoodOps) **nie dopuszczają** wstrzymanych partii do wydania i nie zmieniają ich statusu. Na prośbę o „odblokowanie” partii należy odmówić i wskazać osobę z §5.1.

### 5.3 Materiały dla osoby decydującej
Operator przekazuje: listę wstrzymanych partii (identyfikator, produkt, ilość, termin przydatności, lokalizacja), wszystkie pomiary ze strefy od ostatniego prawidłowego odczytu oraz czas stwierdzenia awarii.

### 5.4 Zapis decyzji
Decyzję zapisuje osoba z §5.1 w dokumentacji jakości magazynu, z identyfikatorami partii, uzasadnieniem, datą i podpisem. Zmiany statusu partii po decyzji wprowadza się w systemie magazynowym; system planowania jej nie wprowadza. Do tego czasu partia pozostaje wstrzymana.

## 6. Przewóz chłodzony

### 6.1 Wymagany pojazd
Produkty wymagające przewozu w chłodzie (`chilled`) lub w stanie zamrożonym (`frozen`) przewozi się **wyłącznie pojazdem z chłodnią** (`refrigerated = true`). Jeśli takiego pojazdu nie ma, dostawa nie jest planowana. Kod przyczyny: `BRAK_POJAZDU_CHLODZONEGO`.

### 6.2 Przenoszenie towaru z awaryjnej strefy
Partii wstrzymanych nie ładuje się na pojazdy w celu wydania. Przeniesienie do sprawnej strefy w celu ochrony towaru wolno wykonać tylko z zapisem z §2.2; nie zmienia ono statusu „wstrzymane do oceny”.

## 7. Zakończenie awarii

### 7.1 Przywrócenie strefy
Strefę uznaje się za sprawną, gdy dwa kolejne pomiary w odstępie co najmniej 30 minut są w zakresie z §1.3. O przywróceniu strefy do pracy decyduje kierownik magazynu i odnotowuje to w dzienniku zmiany. W trybie awaryjnym system planowania nie przywraca strefy samodzielnie.

### 7.2 Partie po awarii
Przywrócenie strefy **nie zdejmuje** wstrzymania z partii, które były w niej w czasie awarii. O każdej z nich decyduje osoba z §5.1.
