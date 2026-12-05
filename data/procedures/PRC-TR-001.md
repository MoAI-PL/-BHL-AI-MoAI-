---
id: PRC-TR-001
title: Transport i dostawy
version: "1.0"
valid_from: 2026-10-01
owner: Kierownik magazynu (DEMO)
demo: true
---

> **DEMO.** Procedura fikcyjna, przygotowana na potrzeby prototypu Offline FoodOps dla fikcyjnego Magazynu „Północ”. Oparta na publicznych wzorcach (zob. `ZRODLA.md`). Nie jest procedurą żadnego prawdziwego magazynu.

## 1. Zakres

### 1.1 Kiedy stosować
Procedurę stosuje się przy planowaniu kursów własnymi pojazdami magazynu, także w trybie awaryjnym bez map i systemu transportowego.

### 1.2 Źródła danych
Planuje się wyłącznie na podstawie **lokalnego wykazu tras** (dystans, czas przejazdu, data aktualności wykazu) i **wykazu pojazdów** (ładowność, chłodnia, paliwo, rezerwa paliwa, spalanie, dostępność).

## 2. Kursy

### 2.1 Jeden odbiorca na kurs
Jeden kurs to dostawa do **jednego odbiorcy** z powrotem do magazynu.

### 2.2 Kolejne kursy
Pojazd wykonuje kolejny kurs tylko wtedy, gdy ma na niego **czas w horyzoncie planu** i **wystarczające paliwo** (§4). Kursy jednego pojazdu nie mogą się nakładać w czasie.

### 2.3 Czas kursu
Czas kursu = przejazd do odbiorcy + rozładunek + **przejazd powrotny**. Czas rozładunku jest stały i ustalony w konfiguracji (DEMO: 20 minut). Kurs, który nie mieści się w horyzoncie planu albo w czasie dostępności pojazdu, nie jest planowany (kod `BRAK_CZASU_W_HORYZONCIE`).

## 3. Ładowność

### 3.1 Masa ładunku
Masę ładunku liczy się w kilogramach z masy jednostki produktu i liczby jednostek.

### 3.2 Przekroczenie ładowności
Ładunku ponad ładowność pojazdu nie zabiera się. Nadwyżkę planuje się na kolejny kurs, a jeśli to niemożliwe, zostaje brak (kod `PRZEKROCZONA_LADOWNOSC`).

## 4. Paliwo

### 4.1 Zużycie na kurs
Paliwo na kurs = 2 × dystans × spalanie na 100 km / 100 (droga tam i z powrotem).

### 4.2 Rezerwa
Po każdym kursie w zbiorniku musi zostać **rezerwa paliwa** określona dla pojazdu w wykazie pojazdów. Kursu, po którym rezerwa nie zostanie zachowana, nie planuje się (kod `BRAK_PALIWA`).

### 4.3 Brak tankowania w trybie awaryjnym
Bez potwierdzonej możliwości tankowania liczy się wyłącznie paliwo obecnie w zbiorniku.

## 5. Warunki przewozu

### 5.1 Produkty chłodzone i mrożone
Produkty wymagające przewozu w chłodzie (`chilled`) lub zamrożone (`frozen`) przewozi się **wyłącznie pojazdem z chłodnią**. Bez takiego pojazdu dostawa nie jest planowana (kod `BRAK_POJAZDU_CHLODZONEGO`, zob. `PRC-CH-001` §6.1).

### 5.2 Produkty suche
Produkty suche (`ambient`) można przewozić każdym pojazdem.

## 6. Brakujące dane i zdarzenia transportowe

### 6.1 Brak trasy
Jeśli odbiorcy nie ma w lokalnym wykazie tras, **nie zgaduje się dystansu**. Kurs oznacza się jako „nie potwierdzono” z informacją, której trasy brakuje (kod `BRAK_TRASY`).

### 6.2 Brak parametru pojazdu
Jeśli w wykazie brakuje parametru pojazdu potrzebnego do obliczeń (np. ładowności, paliwa, spalania), kurs oznacza się jako „nie potwierdzono” z nazwą brakującego parametru (kod `BRAK_PARAMETRU_POJAZDU`).

### 6.3 Oznaczenie źródła informacji o drogach
Każda informacja o drodze w planie jest oznaczona jako pochodząca **z lokalnego wykazu tras**, z datą aktualności wykazu. Kierowca potwierdza przejezdność na miejscu.

### 6.4 Pojazd niedostępny
Po zapisaniu zdarzenia „pojazd niedostępny” (`vehicle_unavailable`) pojazdu nie planuje się do kursów.

### 6.5 Droga zamknięta
Po zapisaniu zdarzenia „droga zamknięta” (`route_closed`) trasę traktuje się jak nieobecną w lokalnym wykazie (§6.1): kurs „nie potwierdzono”, kod `BRAK_TRASY`.

## 7. Kody przyczyn transportowych
| Kod | Znaczenie |
|---|---|
| `BRAK_POJAZDU_CHLODZONEGO` | brak sprawnego pojazdu z chłodnią dla produktu chłodzonego lub mrożonego |
| `PRZEKROCZONA_LADOWNOSC` | ładunek przekracza ładowność i nie mieści się w kolejnym kursie |
| `BRAK_PALIWA` | po kursie nie zostałaby rezerwa paliwa |
| `BRAK_CZASU_W_HORYZONCIE` | kurs nie mieści się w horyzoncie planu lub dostępności pojazdu |
| `BRAK_TRASY` | brak trasy do odbiorcy w lokalnym wykazie |
| `BRAK_PARAMETRU_POJAZDU` | brak parametru pojazdu potrzebnego do obliczeń |
