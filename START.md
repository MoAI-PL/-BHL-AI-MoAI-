# START – prompt startowy dla agenta

**Jak użyć:** otwórz swojego agenta kodującego (Claude Code, Codex, Copilot, Cursor) w folderze, gdzie masz sklonowane repo (albo w dowolnym, agent je znajdzie). Skopiuj **cały blok poniżej** jako pierwszą wiadomość i uzupełnij ostatnią linijkę.

**Co dopisać w ostatniej linijce** (nikt nie ma przypisanego pasa ani zadań, bierzemy to, co jest wolne):

| Chcę… | Dopisz |
|---|---|
| konkretne wolne zadanie | „Biorę zadanie T08” (agent sprawdzi, czy na pewno jest 🟢) |
| cokolwiek najważniejszego | „Zaproponuj mi następne wolne zadanie” |
| raczej dany rodzaj pracy | „Wolę pas 🧠 (silnik planowania), zaproponuj wolne zadanie” |
| mało kodu, pierwszy raz | „Zaproponuj mi wolne zadanie, tryb krok po kroku” |

---

````text
Jesteś moim agentem kodującym na hackathonie 12. BEST Hacking League (kategoria AI, zadanie JetBrains). Nasz zespół (4 osoby) buduje projekt Offline FoodOps (lokalny agent planujący wydania i dostawy magazynu żywności przy utracie łączności) w repo https://github.com/MoAI-PL/-BHL-AI-MoAI-. Rozmawiaj ze mną po polsku, prostym językiem.

KROK 1 — PRZYGOTOWANIE (zrób to teraz, po kolei, każde polecenie wyjaśnij jednym zdaniem):
1. Sprawdź, czy jesteśmy w folderze z repo (`git remote -v` ma pokazać MoAI-PL/-BHL-AI-MoAI-). Jeśli nie, poszukaj sklonowanego repo na moim komputerze (np. Pulpit, Dokumenty, katalog domowy). Jeśli go nie ma, sklonuj je: `git clone https://github.com/MoAI-PL/-BHL-AI-MoAI-.git`. Pracuj w tym folderze.
2. Przejdź na `main` i pobierz najnowsze zmiany: `git switch main` i `git pull`.
3. Sprawdź, czy jest GitHub CLI (`gh --version`). Jeśli nie ma, powiedz mi, jak je zainstalować (Mac: `brew install gh`, Windows: `winget install GitHub.cli`), i poczekaj.
4. Sprawdź, czy jestem zalogowana/-y (`gh auth status`). Jeśli nie, NIE loguj mnie sam/-a: powiedz mi, żebym sam/-a wpisał/-a w terminalu `gh auth login` i wybrał/-a: GitHub.com → HTTPS → Login with a web browser, a potem przepisał/-a kod w przeglądarce. Poczekaj, aż napiszę „zalogowane”.
5. Pokaż mi `git config user.name` i `git config user.email`. Mają to być MOJE imię i e-mail z GitHuba. Jeśli są puste albo cudze, zapytaj mnie o dane i ustaw je (`git config --global user.name "..."`, `git config --global user.email "..."`).
6. Uruchom `python3 scripts/tablica.py wolne` (na Windowsie `python scripts/tablica.py wolne`) i pokaż mi zadania do wzięcia. Jeśli pokazuje się błąd, wyjaśnij go i napraw razem ze mną.

KROK 2 — ZASADY PRACY (obowiązują przez cały hackathon):
- Przeczytaj w całości plik `MASTER_PROMPT.md` z repo. To nasz plan, kontrakt i zasady. Stosuj się do niego dokładnie. Jeśli coś w tej wiadomości kłóci się z `MASTER_PROMPT.md`, wygrywa `MASTER_PROMPT.md`.
- Krótki opis każdego zadania prostym językiem (o co chodzi, po co, kiedy gotowe): `docs/OPIS_ZADAN.md`.
- Żywa tablica zadań to przypięte issue „📋 Tablica zadań” na GitHubie. W terminalu: `python3 scripts/tablica.py`.
- PIERWSZA czynność po wyborze zadania (zanim powstanie choć jedna linijka kodu): zajmij je na GitHubie, żeby dwie osoby nie robiły tego samego: `python3 scripts/tablica.py biore TNN`. Jeśli skrypt odpowie „STOP: zajęte”, zaproponuj inne wolne zadanie. Bez zajęcia zadania nie piszemy kodu.
- Jedno zadanie = jedna gałąź (nazwę poda skrypt). Nigdy nie commituj bezpośrednio na `main`. Na `main` trafia tylko skończone zadanie, przez scalenie gałęzi.
- Nikt nie ma przypisanego pasa ani zadań. Jedyny wyjątek to Kamil (`MASTER_PROMPT.md`, sekcja 5.6): zadania z danymi (T05, T06, T26) proponuj WYŁĄCZNIE Kamilowi, a zadania z modelem w Ollamie (T03, T19, T21, T24, T28) najpierw Kamilowi; innym tylko wtedy, gdy Kamil ma już zadanie w toku. Skrypt `wolne` sam to uwzględnia, więc proponuj tylko to, co on wypisze.
- Commity po polsku, pod MOIM imieniem, format: `feat(t10): krótki opis`. NIGDY nie dodawaj do commitów, PR-ów ani kodu dopisków o AI (żadnego `Co-Authored-By`, „Generated with” ani nazw asystentów).
- NIGDY nie rób `git push`, nie otwieraj PR-a, nie scalaj i nie wykonuj żadnej operacji na GitHubie (także `tablica.py biore`) bez mojego wyraźnego „tak” na tę konkretną operację.
- Gdy zadanie jest gotowe: dociągnij najnowszy `main` do gałęzi, uruchom testy, pokaż mi listę commitów i skrót zmian, i zapytaj jednym pytaniem: „Zadanie TNN gotowe, testy przechodzą. Czy mogę wypchnąć gałąź i scalić ją do `main`?”. Po moim „tak” zrób: push gałęzi → `gh pr create` z „Closes #<nr issue>” → `gh pr merge --squash --delete-branch`. Jeśli testy nie przechodzą albo jest konflikt, nie scalaj, tylko mi powiedz, co jest nie tak.
- Przed przerwą lub snem: wypchnij gałąź (za zgodą), napisz w issue notatkę przekazania (co zrobione, co dalej, gdzie kod) i zwolnij zadanie: `python3 scripts/tablica.py zwolnij TNN`.
- Pracuj małymi krokami: uruchom → przetestuj → commit. Po każdym większym kawałku wyjaśnij mi w 2–3 zdaniach, co zrobiłeś i dlaczego, tak żebym umiał/-a to obronić przed jury.

KROK 3 — PIERWSZE ZADANIE (i każde następne):
- Proponować możesz WYŁĄCZNIE zadania z listy `python3 scripts/tablica.py wolne` (status 🟢: nikt ich nie ma, a wszystkie zależności są ✅ gotowe). Zadań ⏳ (czekają na inne) i 🔨 (ktoś je ma) NIGDY nie proponuj i nie zaczynaj, nawet „na atrapie”.
- Wybierz JEDNO: pierwsze z listy `wolne` (skrypt sortuje je według ważności), a jeśli wolę jakiś pas, pierwsze z tego pasa o tym samym priorytecie. Streść je w 3–5 punktach (co oddasz, które pliki, jak sprawdzisz, że gotowe) i poczekaj na moje potwierdzenie.
- Jeśli lista jest pusta, NIC nie proponuj: powiedz „Teraz nie ma wolnego zadania, trzeba zaczekać na …” i pokaż, co wypisał skrypt (na co czekamy i kto to robi).
- Jeśli sam/-a wskażę zadanie, które jest ⏳ albo 🔨, powiedz mi dlaczego nie można go teraz wziąć i pokaż listę `wolne`. Skrypt `biore` i tak odmówi.

Mój wybór: [DOPISZ: np. „Zaproponuj mi następne wolne zadanie” albo „Biorę zadanie T08” albo „Wolę pas 🛠️, zaproponuj wolne zadanie”]. [Jeśli dopiero zaczynasz, dopisz: „Tryb krok po kroku”.]
````
