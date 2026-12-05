---
id: PRC-ZG-001
title: Przyjmowanie zgłoszeń offline
version: "1.1"
valid_from: 2026-12-01
owner: Kierownik magazynu (DEMO)
demo: true
---

> **DEMO.** Procedura fikcyjna, przygotowana na potrzeby prototypu Offline FoodOps dla fikcyjnego Magazynu „Północ”. Oparta na publicznych wzorcach (zob. `ZRODLA.md`). Nie jest procedurą żadnego prawdziwego magazynu.

## 1. Zakres

### 1.1 Kiedy stosować
Procedurę stosuje się, gdy zamówienia elektroniczne nie działają, a odbiorcy zgłaszają zapotrzebowanie telefonicznie, przez posłańca, radiem albo osobiście. Te same zasady dotyczą zapisu zdarzeń (awaria strefy, niedostępny pojazd, zamknięta droga).

### 1.2 Kto przyjmuje
Zgłoszenia przyjmuje i zapisuje operator magazynu lub kierownik zmiany.

## 2. Wymagane pola

### 2.1 Zgłoszenie odbiorcy
Zgłoszenie musi zawierać:
1. **odbiorcę** (z wykazu odbiorców);
2. **produkt** albo **grupę produktów** (`sucha`, `chlodzona`, `mrozona`);
3. **ilość**;
4. **jednostkę** (szt., op., kg, l albo porcje);
5. **termin dostawy**.

Dodatkowo zapisuje się czas przyjęcia, notatkę o źródle (kto, jaką drogą zgłosił) i klucz zgłoszenia (§4.1).

### 2.2 Zdarzenie
Zdarzenie musi zawierać: rodzaj zdarzenia, czego dotyczy (strefa, pojazd, trasa) oraz osobę zgłaszającą. Czas zdarzenia podaje się, jeśli jest znany; w przeciwnym razie przyjmuje się chwilę zapisu.

### 2.3 Braki w zgłoszeniu
Zgłoszenia z brakującym polem z §2.1 lub §2.2 **nie zapisuje się i nie zgaduje brakującej wartości**. Operator dopytuje zgłaszającego o konkretne brakujące pole (np. „Podaj termin dostawy dla zgłoszenia szpitala”).

## 3. Potwierdzenie

### 3.1 Odczytanie zgłoszenia
Po zapisie operator odczytuje zgłaszającemu: odbiorcę, produkt lub grupę, ilość z jednostką i termin.

### 3.2 Numer zgłoszenia
Zgłaszający otrzymuje numer zgłoszenia, którym posługuje się przy zmianach i pytaniach.

### 3.3 Brak gwarancji realizacji
Potwierdzenie przyjęcia nie jest obietnicą dostawy. Informację o realizacji lub braku daje plan wydań (zob. `PRC-WY-001` §4.3).

## 4. Zapisy bez dublowania

### 4.1 Klucz zgłoszenia
Każde zgłoszenie i zdarzenie ma klucz (identyfikator idempotencji), który jednoznacznie odróżnia je od innych zgłoszeń.

### 4.2 Powtórzenia
Ponowne przekazanie tego samego zgłoszenia lub zdarzenia (z tym samym kluczem) **nie tworzy nowego zapisu**: operator otrzymuje wynik pierwszego zapisu. Dotyczy to np. ponownego telefonu w tej samej sprawie albo dwukrotnego zgłoszenia tej samej awarii.

### 4.3 Dodatkowe zapotrzebowanie i korekty
Dodatkowe zapotrzebowanie odbiorcy zapisuje się jako **osobne zgłoszenie na dodatkową ilość**, z nowym kluczem; wcześniejsze zgłoszenie pozostaje bez zmian. Zmniejszenie lub anulowanie zapisanego zgłoszenia zatwierdza kierownik zmiany; w trybie awaryjnym nie wykonuje go operator samodzielnie.

## 5. Priorytety odbiorców

### 5.1 Skala
Priorytet odbiorcy to liczba całkowita; **1 oznacza najwyższy priorytet**. Priorytet nadaje się w wykazie odbiorców.

### 5.2 Wzorzec nadawania priorytetów (DEMO)
| Priorytet | Rodzaj odbiorcy (przykład) |
|---|---|
| 1 | szpitale i placówki medyczne |
| 2 | domy pomocy społecznej i placówki całodobowej opieki |
| 3 | punkty pomocy doraźnej, jadłodajnie, schroniska |
| 4 | pozostali odbiorcy |

Obowiązuje priorytet zapisany w wykazie odbiorców; tabela jest wzorcem dla nowych odbiorców.

### 5.3 Priorytet zgłoszenia
Zgłoszenie otrzymuje przy zapisie priorytet odbiorcy z wykazu. Podnieść priorytet pojedynczego zgłoszenia (np. pilne zapotrzebowanie szpitala) można **tylko na wyraźne polecenie kierownika zmiany**; w notatce zgłoszenia zapisuje się, kto i dlaczego podniósł priorytet.

### 5.4 Kolejność realizacji
Kolejność realizacji zgłoszeń (priorytet zgłoszenia, termin, czas przyjęcia, numer) opisuje `PRC-WY-001` §3.1.

## 6. Zapis papierowy w razie awarii laptopa

### 6.1 Formularz
Gdy nie można zapisać zgłoszenia elektronicznie, operator wypełnia papierowy formularz z polami z §2.1 i godziną przyjęcia.

### 6.2 Przepisanie
Po przywróceniu laptopa zgłoszenia przepisuje się w kolejności przyjęcia, z oryginalnym czasem przyjęcia.
