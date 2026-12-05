---
id: PRC-WY-001
title: Wydania towaru
version: "1.1"
valid_from: 2026-12-01
owner: Kierownik magazynu (DEMO)
demo: true
---

> **DEMO.** Procedura fikcyjna, przygotowana na potrzeby prototypu Offline FoodOps dla fikcyjnego Magazynu „Północ”. Oparta na publicznych wzorcach (zob. `ZRODLA.md`). Nie jest procedurą żadnego prawdziwego magazynu.

## 1. Zakres

### 1.1 Kiedy stosować
Procedurę stosuje się przy planowaniu i kompletacji wydań dla odbiorców, także w trybie awaryjnym bez systemu centralnego, na podstawie ostatniego lokalnego eksportu stanów.

### 1.2 Plan to projekt
Plan wydań jest **projektem do zatwierdzenia przez operatora**. Przygotowanie ani przeliczenie planu nie zmniejsza stanu magazynowego. Stan zmienia się dopiero po faktycznym wydaniu towaru.

### 1.3 Czas danych
Plan liczy się dla jawnie podanego czasu planu i zawsze podaje czas eksportu danych źródłowych, z których powstał.

## 2. Ilość dostępna do wydania

### 2.1 Rezerwacje
Ilość dostępna partii = stan partii − rezerwacje na tę partię. Ilości zarezerwowanej nie planuje się do innych wydań.

### 2.2 Partie wyłączone z wydań
Z planu wydań wyłącza się partie:
1. **przeterminowane**, także takie, którym termin przydatności minie przed planowaną dostawą (kod `PRZETERMINOWANA`);
2. **wstrzymane**, w tym wstrzymane po awarii chłodni (kod `WSTRZYMANA_AWARIA`, zob. `PRC-CH-001` §3);
3. takie, które według zapisanych danych **nie spełniają warunków przechowywania** produktu, np. pomiary strefy poza zakresem (kod `WARUNKI_PRZECHOWYWANIA`, zob. `PRC-CH-001` §4.4).

### 2.3 Polityka terminów (DEMO)
Magazyn „Północ” nie wydaje produktów po upływie żadnego terminu podanego na opakowaniu („należy spożyć do” ani „najlepiej spożyć przed”). Jest to zasada ostrzejsza niż wymagają przepisy, przyjęta dla prostoty pracy w trybie awaryjnym.

### 2.4 Uzasadnienie wyłączeń
Każde wyłączenie partii jest wymienione w planie z kodem przyczyny i krótkim opisem.

## 3. Kolejność realizacji

### 3.1 Kolejność zgłoszeń
Zgłoszenia realizuje się w kolejności:
1. **priorytet zgłoszenia** (1 = najwyższy); domyślnie jest to priorytet odbiorcy z wykazu, a podnieść go może kierownik zmiany (zob. `PRC-ZG-001` §5);
2. **termin dostawy** (wcześniejszy pierwszy);
3. **czas przyjęcia zgłoszenia** (wcześniejszy pierwszy);
4. **numer zgłoszenia** (rozstrzyga ostatecznie, żeby kolejność była jednoznaczna).

### 3.2 FEFO
W obrębie produktu wydaje się według zasady **FEFO** („first expired, first out”): najpierw partie z najkrótszym terminem przydatności, wybierane spośród partii kwalifikujących się do wydania (§2).

### 3.3 Zgłoszenia w porcjach z grupy produktów
Zgłoszenie w porcjach z grupy (np. „80 porcji żywności suchej”) przelicza się na jednostki według liczby porcji w jednostce produktu. Wydaje się **całe jednostki**, zaokrąglając w górę, żeby pokryć zapotrzebowanie; jeśli zapasu nie starcza, reszta trafia do braków (§4.2). Partie wybiera się według FEFO w całej grupie produktów.

## 4. Częściowa realizacja

### 4.1 Zasada
Częściowa realizacja zgłoszenia jest dozwolona. Wydaje się tyle, ile pozwalają dostępne partie i transport.

### 4.2 Braki
Niezrealizowana ilość trafia do braków z ilością, jednostką i kodem przyczyny, np. `BRAK_ZAPASU` (brak zapasu po uwzględnieniu rezerwacji) albo przyczyną transportową z `PRC-TR-001` §7.

### 4.3 Informacja dla odbiorcy
Operator informuje odbiorcę, ile zabrakło i dlaczego, zanim pojazd wyjedzie.

## 5. Kompletacja

### 5.1 Lista kompletacyjna
Kompletuje się według listy z planu: zgłoszenie, partia, lokalizacja (strefa i regał), ilość i jednostka, kurs pojazdu.

### 5.2 Zgodność z planem
Nie podmienia się partii podczas kompletacji. Jeśli partii nie ma na miejscu albo jest uszkodzona, operator nie kompletuje tej pozycji, zgłasza rozbieżność kierownikowi zmiany i przelicza plan.

### 5.3 Jedna ilość, jeden odbiorca
Ta sama ilość z partii nie może być przypisana dwóm odbiorcom. Suma wydań z partii nie przekracza jej ilości dostępnej (§2.1).

## 6. Zatwierdzenie i wersje planu

### 6.1 Zatwierdzenie
Plan zatwierdza operator lub kierownik zmiany. Plan, który narusza zasady z §5.3 albo `PRC-TR-001` (np. nakładające się kursy pojazdu, ładunek w niewykonalnym kursie), **nie jest zapisywany ani zatwierdzany**; operator otrzymuje listę naruszeń.

### 6.2 Wersje
Przeliczenie planu niczego nie zapisuje. Dopiero zapis planu tworzy nową wersję; poprzednie wersje zostają. Przy nowej wersji operator sprawdza, które przydziały, kursy, wstrzymania i braki się zmieniły, jak było, jak jest i dlaczego.
