# Źródła wzorców procedur (DEMO)

Procedury w tym katalogu (`PRC-CH-001`, `PRC-WY-001`, `PRC-TR-001`, `PRC-ZG-001`) są **fikcyjne** i opisują fikcyjny Magazyn „Północ” (DEMO). Nie kopiują treści żadnego dokumentu. Ich układ i zasady wzorowaliśmy na publicznych aktach prawnych i wytycznych wymienionych niżej. Wartości liczbowe oznaczone w procedurach jako DEMO (np. odstęp pomiarów 30 min, czas rozładunku 20 min, zakres 0–4 °C dla strefy chłodzonej) są naszymi uproszczeniami na potrzeby prototypu.

Reguły planowania w procedurach są celowo zgodne 1:1 z regułami silnika (`MASTER_PROMPT.md`, sekcje 8.1–8.8), żeby agent cytował procedurę, która mówi to samo, co liczy kod. Tam, gdzie nasze procedury są **ostrzejsze niż przepisy**, zaznaczamy to w tabeli.

Źródła sprawdzone 2026-12-05.

## Wzorce

| # | Źródło | Na czym się wzorowaliśmy | Gdzie użyte |
|---|---|---|---|
| 1 | Rozporządzenie (WE) nr 852/2004 w sprawie higieny środków spożywczych: art. 5 (procedury oparte na zasadach HACCP) i załącznik II, rozdz. IX pkt 5 (łańcuch chłodniczy nie może zostać przerwany) | monitorowanie, działania korygujące, zapis pomiarów, wstrzymanie produktu do oceny. Przepis dopuszcza krótkie okresy poza kontrolą temperatury, jeśli nie stwarza to ryzyka dla zdrowia; **nasza procedura jest ostrzejsza**: po awarii strefy wstrzymuje wszystkie partie do oceny | `PRC-CH-001` §2–§5 |
| 2 | Rozporządzenie (WE) nr 853/2004 ustanawiające szczególne przepisy dotyczące higieny w odniesieniu do żywności pochodzenia zwierzęcego, załącznik III | temperatury maksymalne zależne od produktu (m.in. mięso 7 °C, drób 4 °C, podroby 3 °C, mięso mielone 2 °C, mrożone −18 °C), utrzymywane także w transporcie. **Nasz jednolity zakres 0–4 °C to uproszczenie DEMO**; zakres podany przy produkcie ma pierwszeństwo | `PRC-CH-001` §1.3, §6 |
| 3 | Dyrektywa Rady 89/108/EWG w sprawie środków spożywczych szybko mrożonych, art. 5 | −18 °C lub niżej w każdym punkcie produktu, krótkie wahania w górę do 3 °C w transporcie | `PRC-CH-001` §1.3 |
| 4 | Rozporządzenie Komisji (WE) nr 37/2005 z 12 stycznia 2005 r. w sprawie monitorowania temperatur w środkach transportu, magazynach i składach żywności szybko mrożonej (Dz.U. UE L 10 z 13.01.2005) | pomiar temperatury w częstych i regularnych odstępach, przechowywanie zapisów | `PRC-CH-001` §4 |
| 5 | Rozporządzenie (UE) nr 1169/2011 w sprawie przekazywania konsumentom informacji na temat żywności, art. 24 i załącznik X | rozróżnienie terminów: „należy spożyć do” (po nim żywność uznaje się za niebezpieczną) i „najlepiej spożyć przed” (jakość). **Nasza polityka DEMO jest ostrzejsza**: wyklucza z wydań oba po upływie | `PRC-WY-001` §2.2–§2.3 |
| 6 | Komunikat Komisji – Wytyczne UE w sprawie przekazywania żywności (2017/C 361/01), Dz.U. UE C 361 z 25.10.2017 | identyfikowalność partii, przekazywanie żywności organizacjom pomocowym, rola terminów przydatności | `PRC-WY-001`, `PRC-ZG-001` |
| 7 | Umowa o międzynarodowych przewozach szybko psujących się artykułów żywnościowych i o specjalnych środkach transportu przeznaczonych do tych przewozów (ATP), Genewa, 1 września 1970 r. (UNECE) | przewóz żywności chłodzonej i mrożonej specjalnymi środkami transportu z urządzeniem chłodniczym. Umowa dotyczy przewozów **międzynarodowych**; lokalne dostawy Magazynu „Północ” jej nie podlegają, korzystamy z niej tylko jako wzorca | `PRC-CH-001` §6, `PRC-TR-001` §5 |
| 8 | Codex Alimentarius, CXC 1-1969 *General Principles of Food Hygiene* (FAO/WHO), rewizja z 2020 r. z załącznikiem o systemie HACCP | dobre praktyki higieniczne, zasady HACCP, działania korygujące, weryfikacja i dokumentacja | `PRC-CH-001` |
| 9 | Ustawa z dnia 25 sierpnia 2006 r. o bezpieczeństwie żywności i żywienia (pierwotnie Dz.U. 2006 nr 171 poz. 1225) | krajowe ramy odpowiedzialności podmiotu działającego na rynku spożywczym za bezpieczeństwo żywności (rolę „uprawnionej osoby ds. jakości” przyjęliśmy jako rozwiązanie DEMO) | `PRC-CH-001` §5 |

Zasada FEFO („first expired, first out”) i FIFO to ogólnie przyjęte praktyki magazynowe, nie konkretny dokument.

## Licencje i ponowne wykorzystanie

- Akty prawne i komunikaty UE (pozycje 1–6) są publikowane w EUR-Lex i można je ponownie wykorzystywać na zasadach EUR-Lex; dla dokumentów Komisji (pozycje 4 i 6) zasady określa decyzja Komisji 2011/833/UE w sprawie ponownego wykorzystywania dokumentów Komisji.
- Polskie akty prawne (pozycja 9) nie są przedmiotem prawa autorskiego (art. 4 pkt 1 ustawy z dnia 4 lutego 1994 r. o prawie autorskim i prawach pokrewnych).
- Umowa ATP (pozycja 7) i Codex Alimentarius (pozycja 8) to publiczne dokumenty organizacji międzynarodowych. Nie kopiujemy ich treści, korzystamy tylko z ogólnych zasad.
- Treść procedur w tym katalogu jest naszym własnym, fikcyjnym tekstem i podlega licencji repozytorium.
