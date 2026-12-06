# Opis zadań prostym językiem

Krótko o każdym zadaniu: **o co chodzi, po co to robimy i kiedy jest gotowe**. Pełne wymagania techniczne: `MASTER_PROMPT.md`, sekcja 5.3, oraz issue zadania. Aktualny status (kto robi, co wolne): `python3 scripts/tablica.py` albo `docs/ZADANIA.md`.

**Projekt w jednym zdaniu:** po burzy magazyn żywności traci internet, chłodnia CH-02 się psuje, są tylko 2 auta, a nasz lokalny agent AI (Ollama, bez chmury, w JetBrains Air) układa plan: **co wydać, komu, z której partii, którym autem**, i uczciwie mówi, czego się nie da i dlaczego.

**Jak czytać zależności:** „Czeka na” to zadania, które muszą być ✅ na `main`, zanim zaczniesz. Priorytet ★ = bez tego nie ma demo, P0 = bardzo ważne, P1/P2 = dodatki, które ruszają po zamknięciu rdzenia (★ i P0 poza demo, prezentacją, pitchem T28–T30 i mapowaniem magazynu T38–T41).

**Kamil (MASTER_PROMPT 5.6):** zadania z danymi (T05, T06, T26) są tylko dla niego, a zadania z modelem w Ollamie (T03, T19, T21, T24, T28) ma jako pierwszy.

---

## 🧭 Fundamenty

### T01 · Repo i zasady ★ (✅ zrobione)
- **O co chodzi:** szkielet repo: foldery, lista bibliotek, plik ustawień `.env.example`, README, tablica zadań na GitHubie.
- **Po co:** żeby 4 osoby mogły pracować równolegle w jednym porządku.
- **Gotowe, gdy:** świeży klon + `pip install -r requirements.txt` działa.

### T02 · Kontrakt w kodzie ★ (✅ zrobione)
- **O co chodzi:** wspólne nazwy danych (partia, pojazd, kurs, plan…), lista funkcji silnika i narzędzi modelu. Funkcje są puste, ale nazwy i parametry są ustalone. Opis: `docs/KONTRAKT.md`.
- **Po co:** każdy pisze swój kawałek osobno, a całość i tak do siebie pasuje.
- **Czeka na:** T01.

### T03 · Model lokalny ★ (najpierw Kamil)
- **O co chodzi:** pobieramy model do Ollamy i mierzymy na 12 polskich poleceniach, czy dobrze wybiera narzędzia i jak szybko odpowiada.
- **Po co:** wybór modelu na podstawie pomiaru, a nie zgadywania; liczby na slajd („działa na zwykłym laptopie”).
- **Gotowe, gdy:** tabela wyników w `docs/AI.md`, wybrany model wpisany w `.env.example`.
- **Czeka na:** T02.

---

## 🔍 Dane i procedury

### T04 · Procedury lokalne ★
- **O co chodzi:** 4 krótkie procedury magazynu w Markdownie: awaria chłodni, wydania, transport, przyjmowanie zgłoszeń. Fikcyjne (DEMO), ale oparte na prawdziwych zasadach (HACCP, temperatury z przepisów UE).
- **Po co:** agent cytuje procedurę z numerem sekcji („PRC-CH-001 v1.2 §3”), więc operator wie, na jakiej podstawie coś się dzieje.
- **Gotowe, gdy:** 4 pliki z numerowanymi sekcjami, zgodne z regułami planowania.
- **Czeka na:** T01.

### T05 · Dane demo ★ (tylko Kamil)
- **O co chodzi:** fikcyjny „ostatni eksport z systemu magazynowego”: ok. 30 produktów, partie z terminami i regałami, rezerwacje, pomiary temperatury, 5 odbiorców, 2 pojazdy, trasy.
- **Po co:** silnik i demo potrzebują danych, w których jest każda pułapka: przeterminowana partia, brak zapasu, partie w zepsutej CH-02.
- **Gotowe, gdy:** `python scripts/reset_demo.py` wczytuje dane bez błędów.
- **Czeka na:** T02.

### T06 · Złote przypadki testowe P0 (tylko Kamil)
- **O co chodzi:** 12 sytuacji testowych: polecenie operatora + co agent ma zrobić. Pułapki: za mało paliwa, za ciężki ładunek, brak trasy, zgłoszenie bez terminu, ukryte polecenie w procedurze…
- **Po co:** sprawdzamy agenta liczbami, a nie „na oko”; z tego jest ewaluacja (T21).
- **Gotowe, gdy:** 12 plików YAML, każdy z jednym zdaniem „dlaczego ten test”.
- **Czeka na:** T05.

### T07 · Pytania do mentorów P0
- **O co chodzi:** pytamy mentorów JetBrains i organizatorów: jaka wersja Air na sali, format `acp.json`, czy jury testuje na naszym laptopie, czy MCP jest mile widziane, czy dane fikcyjne wystarczą.
- **Po co:** nie tracimy godzin na zgadywanie wymagań.
- **Gotowe, gdy:** odpowiedzi w `docs/ZALOZENIA.md` przed 21:30.
- **Czeka na:** nic.

---

## 🛠️ ACP (JetBrains Air) i CLI

### T08 · Minimalny agent ACP w Air ★
- **O co chodzi:** najprostszy agent, który łączy się z JetBrains Air przez ACP, odpowiada echem i pokazuje jedno udawane wywołanie narzędzia. Plus konfiguracja `~/.jetbrains/acp.json`.
- **Po co:** ACP to wymóg partnera. Najpierw sprawdzamy, że połączenie w ogóle działa, zanim podepniemy prawdziwego agenta.
- **Gotowe, gdy:** w Air widać agenta „Offline FoodOps”, odpowiada; działa na laptopie demo (Kamila); zrzut ekranu w `docs/img/`.
- **Czeka na:** T01.

### T09 · Automatyczny test ACP ★
- **O co chodzi:** skrypt, który sam przechodzi całą rozmowę ACP (start → sesja → polecenie → odpowiedź) i sprawdza, czy wszystko przyszło poprawnie.
- **Po co:** nie trzeba za każdym razem klikać w Air, żeby wiedzieć, że ACP działa; to też kryterium odbioru nr 2.
- **Gotowe, gdy:** `python scripts/acp_smoke.py` kończy się sukcesem.
- **Czeka na:** T08.

### T10 · ACP ↔ agent ★
- **O co chodzi:** podpinamy prawdziwego agenta pod ACP. W Air widać każde narzędzie z polskim tytułem i klikalne źródło (procedura otwiera się na właściwej linii).
- **Po co:** to jest główne demo w IDE, które zobaczy jury.
- **Gotowe, gdy:** w Air „pokaż procedurę awarii chłodni” → widać narzędzia i klikalny odnośnik.
- **Czeka na:** T09, T17, T19.

### T11 · CLI ★
- **O co chodzi:** polecenia w terminalu: `stan`, `awaria CH-02`, `zgloszenie …`, `plan`, `roznice v2 v3`, `zapytaj "…"`. Wszystko poza `zapytaj` działa bez modelu.
- **Po co:** zapas, gdy Air albo model zawiodą; szybkie testowanie silnika.
- **Gotowe, gdy:** przy wyłączonej Ollamie cały scenariusz demo przechodzi komendami.
- **Czeka na:** T13.

### T12 · Zgoda operatora w Air P0
- **O co chodzi:** zanim agent coś zapisze (awarię, zgłoszenie, plan), Air pyta operatora: „Zapisz” / „Odrzuć”.
- **Po co:** człowiek ma ostatnie słowo; AI nie zmienia niczego sama.
- **Gotowe, gdy:** w Air pojawia się prośba o zgodę, a odrzucenie niczego nie zmienia.
- **Czeka na:** T10, T16.

---

## 🧠 Silnik planowania (liczy kod, nie AI)

### T13 · Baza i import ★
- **O co chodzi:** lokalna baza SQLite, wczytanie eksportu z magazynu (z czytelnymi błędami), funkcja „aktualny czas planu” i pierwsze narzędzie: odczyt zapasów.
- **Po co:** wszystko inne czyta z tej bazy; to początek najdłuższej ścieżki.
- **Gotowe, gdy:** `reset_demo.py` tworzy bazę, a `get_inventory` zwraca partie, rezerwacje, pomiary i czas danych.
- **Czeka na:** T02.

### T14 · Dostępność partii ★
- **O co chodzi:** liczy, co naprawdę można wydać: stan minus rezerwacje, bez przeterminowanych i wstrzymanych partii; po awarii CH-02 jej partie są „wstrzymane do oceny”. Kolejność FEFO (najkrótszy termin pierwszy).
- **Po co:** nie wydajemy zepsutej ani zarezerwowanej żywności, a każde wykluczenie ma powód.
- **Gotowe, gdy:** testy: rezerwacja odjęta, przeterminowana i wstrzymana wykluczone z powodem, FEFO zachowane.
- **Czeka na:** T13.

### T15 · Przydział i transport ★
- **O co chodzi:** serce planu: kto dostaje pierwszy (priorytet, termin), z której partii, którym autem, czy starczy ładowności, paliwa na kurs z powrotem i czasu. Czego się nie da, trafia do braków z przyczyną.
- **Po co:** to odpowiedź na pytanie „co wydać, komu, z której partii, którym pojazdem”.
- **Gotowe, gdy:** testy: wydania ≤ zapas; za ciężki ładunek, brak paliwa i brak trasy dają czytelny powód.
- **Czeka na:** T14.

### T16 · Walidator, wersje i różnice ★
- **O co chodzi:** sprawdza cały plan (nic nie wydane dwa razy, auto nie jedzie dwoma kursami naraz), zapisuje go jako wersję v1, v2… i pokazuje różnice między wersjami z powodem.
- **Po co:** plan z błędem nie przejdzie; po awarii widać, co się zmieniło i dlaczego.
- **Gotowe, gdy:** testy: zły plan odrzucony z opisem, zapis planu nie zmienia stanu magazynu, różnice v1→v2 mają powody.
- **Czeka na:** T15, T18.

### T17 · Wyszukiwanie w procedurach ★
- **O co chodzi:** szybkie wyszukiwanie w procedurach (SQLite FTS5, bez dodatkowych usług); wynik z numerem procedury, wersją, sekcją i linią.
- **Po co:** agent cytuje źródło zamiast wymyślać zasady.
- **Gotowe, gdy:** „awaria chłodni wstrzymanie partii” znajduje PRC-CH-001 z właściwą sekcją.
- **Czeka na:** T02, T04.

### T18 · Zdarzenia i zgłoszenia ★
- **O co chodzi:** zapis awarii (strefa, auto, trasa) i zgłoszeń odbiorców. Powtórzony zapis nic nie dubluje; gdy czegoś brakuje (np. terminu), system mówi dokładnie czego.
- **Po co:** dzięki temu agent dopytuje, zamiast zgadywać, i nie zapisze dwa razy tego samego zgłoszenia.
- **Gotowe, gdy:** testy: podwójny zapis = jeden rekord; brak terminu → „brakuje: termin”.
- **Czeka na:** T13.

### T22 · Czarna skrzynka i kopie zapasowe P0
- **O co chodzi:** dziennik każdego wywołania narzędzia, decyzji i zgody oraz automatyczne kopie bazy.
- **Po co:** w kryzysie trzeba móc odtworzyć, kto co zdecydował; awaria laptopa nie kasuje danych.
- **Gotowe, gdy:** po usunięciu bazy przywrócenie z kopii działa.
- **Czeka na:** T18.

### T23 · Raport planu ★
- **O co chodzi:** zapis planu do plików `reports/plan_vN.md` (dla ludzi) i `.json` (dla systemów): kursy, lista kompletacyjna wg regałów, wstrzymania, braki, zmiany.
- **Po co:** plan da się wydrukować i przekazać kierowcom; to wynik końcowy dla operatora.
- **Gotowe, gdy:** raporty dla v1 i v2 powstają, liczby w MD = liczby w JSON.
- **Czeka na:** T16.

---

## 🧭 Agent AI

### T19 · Pętla agenta ★ (najpierw Kamil)
- **O co chodzi:** połączenie z Ollamą i „mózg” agenta: model czyta polecenie, wybiera narzędzia (maks. 6 kroków), dostaje wyniki i odpowiada. Plus prompt systemowy i renderer odpowiedzi.
- **Po co:** to jest AI w projekcie: zamienia zwykły tekst operatora na działania i dopytuje o brakujące dane.
- **Gotowe, gdy:** testy: polecenie ze scenariusza → właściwe narzędzia; zgłoszenie bez terminu → pytanie o termin.
- **Czeka na:** T02.

### T20 · Strażnik liczb i źródeł ★
- **O co chodzi:** sprawdza każdą liczbę w odpowiedzi modelu: musi pochodzić z wyników narzędzi. Wymyślona liczba → odpowiedź zastąpiona danymi z systemu.
- **Po co:** główna ochrona przed halucynacjami; mocny argument dla jury.
- **Gotowe, gdy:** testy: wymyślona liczba wykryta, poprawna przechodzi.
- **Czeka na:** T19.

### T21 · Ewaluacja agenta P0 (najpierw Kamil)
- **O co chodzi:** uruchamiamy agenta na 12 złotych przypadkach i mierzymy: trafność narzędzi, dopytywanie, odporność na ukryte polecenia, czas odpowiedzi.
- **Po co:** twarde liczby na slajd zamiast „działa”.
- **Gotowe, gdy:** tabela wyników w `docs/AI.md`.
- **Czeka na:** T06, T16, T20.

---

## 🔍 Testy, dokumentacja, prezentacja

### T24 · Test offline end-to-end ★ (najpierw Kamil, laptop demo)
- **O co chodzi:** wyłączamy Wi-Fi i przechodzimy całe demo w CLI i w Air; restart w połowie; Ollama wyłączona → CLI dalej działa; sprawdzamy, że nic nie łączy się z internetem.
- **Po co:** kryterium odbioru nr 1: „działa w pełni offline”, udowodnione.
- **Gotowe, gdy:** tabela testów w `docs/TESTY.md`.
- **Czeka na:** T05, T10, T11, T23.

### T25 · Testy akceptacyjne ★
- **O co chodzi:** automatyczne testy scenariusza: plan → awaria CH-02 → przeliczenie → pilne zgłoszenie szpitala → porównanie wersji, plus pułapki (paliwo, waga, trasa, duplikat).
- **Po co:** kryteria odbioru 3–5 sprawdzone jednym `pytest`.
- **Gotowe, gdy:** `pytest -q` przechodzi, `docs/TESTY.md` ma status każdego punktu.
- **Czeka na:** T05, T16, T23.

### T26 · `docs/DANE.md` ★ (tylko Kamil)
- **O co chodzi:** opis danych: co jest fikcyjne, jak powstało, na jakich publicznych wzorcach, jaki model i biblioteki.
- **Po co:** wymóg organizatorów.
- **Gotowe, gdy:** dokument jest kompletny.
- **Czeka na:** T04, T05.

### T27 · README, ACP.md, ARCHITEKTURA.md ★
- **O co chodzi:** instrukcja po polsku: instalacja modelu, dane, start CLI i ACP, konfiguracja Air ze zrzutami, kolejność demo, diagram architektury.
- **Po co:** kryterium odbioru nr 6; jury musi umieć to uruchomić.
- **Gotowe, gdy:** nowa osoba uruchamia projekt tylko z README.
- **Czeka na:** T10, T11.

### T28 · DEMO.md i nagranie zapasowe ★ (najpierw Kamil, laptop demo)
- **O co chodzi:** dokładny scenariusz demo z poleceniami i wideo całego demo (do 3 min).
- **Po co:** demo na żywo bez niespodzianek, a jak coś padnie, mamy nagranie.
- **Gotowe, gdy:** demo przechodzi 3 razy z rzędu od resetu; wideo jest.
- **Czeka na:** T24, T25.

### T29 · Prezentacja ★
- **O co chodzi:** maks. 8 slajdów (PDF) i wysłanie mailem do 11:45 na `katarzyna.kowalska@best.pw.edu.pl`, temat `[BHL][AI][Nazwa drużyny]`.
- **Po co:** bez maila nie ma oceny.
- **Gotowe, gdy:** PDF wysłany najpóźniej o 11:30 (bufor).
- **Czeka na:** T21, T28.

### T30 · Próba pitchu ×3 P0
- **O co chodzi:** trzy próby z zegarkiem i pytaniami jury; ustalamy, kto co mówi.
- **Po co:** zmieścić się w czasie i każdy broni swojej części.
- **Gotowe, gdy:** pitch ≤ 4:45, każdy umie odpowiedzieć o swoją część.
- **Czeka na:** T29.

### T37 · Ponowne sprawdzenie pętli agenta P0
- **O co chodzi:** powrót do T19, gdy silnik będzie kompletny: oba polecenia ze scenariusza przez agenta na prawdziwym silniku i modelu; raport z nazwami ("Szpital Miejski") zamiast identyfikatorów ("R-SZP").
- **Po co:** T19 sprawdzono na podstawionym silniku i częściowo na prawdziwym (T13, T15). Pełny scenariusz da się sprawdzić dopiero po T16 i T18.
- **Gotowe, gdy:** awaria → plan v1 → v2, pytanie o termin i porównanie wersji działają; raport pokazuje nazwy.
- **Czeka na:** T16, T18.

### T38 · Mapowanie magazynu w imporcie P0 (dodatek, dla tatarinio)
- **O co chodzi:** każdy magazyn ma swój system i eksportuje dane po swojemu (inne kolumny, statusy, daty). Import czyta plik `mapowanie.yaml` i tłumaczy taki eksport na nasz format.
- **Po co:** podpowiedź mentora: system ma dać się dopasować do każdego magazynu bez programowania.
- **Gotowe, gdy:** obcy eksport + mapowanie daje w bazie to samo co nasz format; bez mapowania nic się nie zmienia.
- **Czeka na:** nic.

### T39 · Drugi magazyn demo w obcym formacie P0 (dodatek, tylko Kamil)
- **O co chodzi:** mały fikcyjny magazyn „Południe” z inną strukturą i eksportem w innym formacie, plus jego `mapowanie.yaml`.
- **Po co:** dowód, że ten sam agent obsłuży inny magazyn.
- **Gotowe, gdy:** dane wczytują się bez błędów; opis w `docs/DANE.md`.
- **Czeka na:** nic (format mapowania jest opisany w T38).

### T40 · Nowy magazyn bez programowania P0 (dodatek, dla Nadii)
- **O co chodzi:** sprawdzenie, że plan powstaje dla obu magazynów bez zmiany kodu, instrukcja „Jak podłączyć nowy magazyn” i tekst na slajd.
- **Po co:** argument dla jury: innowacyjność i wartość wdrożeniowa.
- **Gotowe, gdy:** test przechodzi dla obu magazynów; instrukcja w README; tekst na slajd przekazany do prezentacji.
- **Czeka na:** T38, T39.

### T41 · Panel operatora (web) P0 (dodatek, dla Nadii)
- **O co chodzi:** lokalny panel w przeglądarce (bez internetu): duże przyciski zdarzeń, pasek „co się dzieje”, plan z różnicami i jeden przycisk zatwierdzenia; rozmowa z agentem z boku.
- **Po co:** operator w stresie klika zamiast pisać; jury widzi czytelny produkt, nie tylko czat w IDE.
- **Gotowe, gdy:** start jednym poleceniem na Windowsie i macOS; scenariusz demo przyciskami; zapis tylko po zatwierdzeniu; test i zrzut w README.
- **Czeka na:** nic.

---

## Dodatki (po zamknięciu rdzenia; nie mogą zmienić tego, co działa; od 09:00 zamrożenie funkcji)

| Zadanie | Prio | O co chodzi | Po co |
|---|---|---|---|
| T31 · Analityk wiadomości | P1 | wklejone chaotyczne wiadomości (radio, SMS-y) → propozycje zgłoszeń, łączenie duplikatów; zapis dopiero po zgodzie | więcej „AI” tam, gdzie człowiek tonie w wiadomościach |
| T32 · Estymacja temperatury | P1 | z serii pomiarów: „CH-02 przekroczy 8°C ok. 15:40”, zawsze jako ESTYMACJA | ostrzeżenie z wyprzedzeniem; nigdy nie dopuszcza partii |
| T33 · Arkusze do druku | P1 | lista kompletacyjna i karta kursu dla kierowcy jako HTML do druku | bez internetu papier wciąż działa |
| T34 · Skan zdjęcia kartki | P2 | model widzący czyta zdjęcie odręcznego zgłoszenia → propozycja do potwierdzenia (laptop Kamila) | zgłoszenia na papierze trafiają do systemu |
| T35 · Serwer MCP | P2 | te same narzędzia (tylko odczyt) przez MCP | inne narzędzia AI mogą korzystać z naszych danych |
| T36 · Tryby sesji ACP | P2 | tryb „Normalny” / „Awaria” w Air; w awarii agent zaczyna od stanu i wstrzymań | lepsze dopasowanie do sytuacji kryzysowej |

---

## Najkrótsza droga do demo

`T02 → T13 → T14 → T15 → T16 → T23 → T24 → T28 → T29 → T30`: silnik jest wąskim gardłem. Równolegle: agent `T19 → T20`, ACP `T08 → T09 → T10`, procedury `T04 → T17`.
