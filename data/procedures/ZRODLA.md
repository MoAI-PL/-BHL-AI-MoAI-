# Źródła wzorców procedur (DEMO)

Procedury w tym katalogu (`PRC-CH-001`, `PRC-WY-001`, `PRC-TR-001`, `PRC-ZG-001`) są **fikcyjne** i opisują fikcyjny Magazyn „Północ” (DEMO). Nie kopiują treści żadnego dokumentu. Ich układ i zasady wzorowaliśmy na publicznych aktach prawnych i wytycznych wymienionych niżej. Wartości liczbowe oznaczone w procedurach jako DEMO (np. odstęp pomiarów 30 min, czas rozładunku 20 min) są naszymi uproszczeniami na potrzeby prototypu.

Reguły planowania w procedurach są celowo zgodne 1:1 z regułami silnika (`MASTER_PROMPT.md`, sekcje 8.1–8.8), żeby agent cytował procedurę, która mówi to samo, co liczy kod.

## Wzorce

| # | Źródło | Na czym się wzorowaliśmy | Gdzie użyte |
|---|---|---|---|
| 1 | Rozporządzenie (WE) nr 852/2004 w sprawie higieny środków spożywczych, art. 5 (procedury oparte na zasadach HACCP) i załącznik II, rozdz. IX (nieprzerywanie łańcucha chłodniczego) | monitorowanie punktów krytycznych, działania korygujące, zapis pomiarów, wstrzymanie produktu do oceny | `PRC-CH-001` §2–§5 |
| 2 | Rozporządzenie (WE) nr 853/2004 ustanawiające szczególne przepisy dotyczące higieny w odniesieniu do żywności pochodzenia zwierzęcego, załącznik III | wymagania temperaturowe przechowywania i przewozu żywności chłodzonej i mrożonej (rząd wielkości zakresów) | `PRC-CH-001` §1.3, §6 |
| 3 | Dyrektywa Rady 89/108/EWG w sprawie środków spożywczych szybko mrożonych | temperatura −18 °C lub niższa dla żywności mrożonej | `PRC-CH-001` §1.3 |
| 4 | Rozporządzenie Komisji (WE) nr 37/2005 w sprawie monitorowania temperatur w środkach transportu, magazynach i składach żywności szybko mrożonej | regularny pomiar i przechowywanie zapisów temperatury | `PRC-CH-001` §4 |
| 5 | Rozporządzenie (UE) nr 1169/2011 w sprawie przekazywania konsumentom informacji na temat żywności (terminy „należy spożyć do” i „najlepiej spożyć przed”) | rozróżnienie rodzajów terminów; nasza polityka DEMO jest ostrzejsza i wyklucza oba po upływie | `PRC-WY-001` §2.2–§2.3 |
| 6 | Komunikat Komisji – Wytyczne UE w sprawie przekazywania żywności (Dz.U. UE C 361 z 25.10.2017) | identyfikowalność partii, przekazywanie żywności organizacjom pomocowym, rola terminów przydatności | `PRC-WY-001`, `PRC-ZG-001` |
| 7 | Umowa ATP (UNECE) o międzynarodowych przewozach szybko psujących się artykułów żywnościowych i o specjalnych środkach transportu przeznaczonych do tych przewozów | przewóz żywności chłodzonej i mrożonej wyłącznie środkami transportu z urządzeniem chłodniczym | `PRC-CH-001` §6, `PRC-TR-001` §5 |
| 8 | Codex Alimentarius, CXC 1-1969 *General Principles of Food Hygiene* (FAO/WHO) | zasady HACCP, działania korygujące, weryfikacja i dokumentacja | `PRC-CH-001` |
| 9 | Ustawa z dnia 25 sierpnia 2006 r. o bezpieczeństwie żywności i żywienia | krajowe ramy odpowiedzialności podmiotu działającego na rynku spożywczym za bezpieczeństwo żywności (rolę „uprawnionej osoby ds. jakości” przyjęliśmy jako rozwiązanie DEMO) | `PRC-CH-001` §5 |

Zasada FEFO („first expired, first out”) i FIFO to ogólnie przyjęte praktyki magazynowe, nie konkretny dokument.

## Licencje i ponowne wykorzystanie

- Akty prawne UE (pozycje 1–6) są publikowane w EUR-Lex; ich ponowne wykorzystanie dopuszcza decyzja Komisji 2011/833/UE. Polskie akty prawne (pozycja 9) nie są przedmiotem prawa autorskiego (art. 4 ustawy o prawie autorskim i prawach pokrewnych).
- Umowa ATP (pozycja 7) i Codex Alimentarius (pozycja 8) to publiczne dokumenty organizacji międzynarodowych. Nie kopiujemy ich treści, korzystamy tylko z ogólnych zasad.
- Treść procedur w tym katalogu jest naszym własnym, fikcyjnym tekstem i podlega licencji repozytorium.
