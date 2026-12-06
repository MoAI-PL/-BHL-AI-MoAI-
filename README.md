# Offline FoodOps

Lokalny agent AI dla magazynu żywności, który podczas utraty łączności (burza, blackout, cyberatak) przygotowuje
**wykonalny plan wydań i dostaw**: co wydać, komu, z której partii i którym pojazdem. Przy każdym niezrealizowanym
zgłoszeniu pokazuje, czego zabrakło i dlaczego. Działa w pełni offline, na lokalnym modelu (Ollama), w **JetBrains Air**
(przez ACP), w **panelu operatora w przeglądarce** i w **terminalu** (CLI), na tym samym silniku.

**Liczy kod, nie model.** Model tylko wybiera narzędzia, dopytuje i tłumaczy wynik. Plan, liczby i walidację robi
deterministyczny silnik, więc wynik jest powtarzalny i sprawdzalny testami.

Projekt na 12. BEST Hacking League (kategoria AI, zadanie JetBrains). Dane są **fikcyjne (DEMO)**, opis w
[`docs/DANE.md`](docs/DANE.md).

| Plan w JetBrains Air | Zgoda operatora przed zapisem |
|---|---|
| ![Plan wydań w Air](docs/img/acp-air-plan.png) | ![Prośba o zgodę w Air](docs/img/acp-air-zgoda.png) |

![Panel operatora po awarii chłodni CH-02](docs/img/panel-operatora.png)

---

## 1. Wymagania

| Co | Wersja | Uwagi |
|---|---|---|
| System | Windows 10/11 albo macOS (Linux też działa) | demo pokazujemy na Windowsie |
| Python | 3.11–3.14 | sprawdzone na Windows 11 i macOS |
| [Ollama](https://ollama.com) | aktualna | model lokalny, ok. 2,5 GB na dysku |
| JetBrains IDE z Air | PyCharm 2026.2 lub nowszy | tylko do pracy w Air; CLI działa bez IDE |

Internet potrzebny jest **tylko raz**, do instalacji. Potem wszystko działa offline.

## 2. Instalacja (raz, póki jest internet)

Polecenia uruchamiaj w katalogu repozytorium. Kolejne kroki są w dwóch wersjach: **Windows** (PowerShell, np.
terminal w PyCharm) i **macOS/Linux**.

**Krok 1. Pobranie repozytorium**

```bash
git clone https://github.com/MoAI-PL/-BHL-AI-MoAI-.git offline-foodops
cd offline-foodops
```

**Krok 2. Środowisko Pythona i biblioteki**

Windows:
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

macOS/Linux:
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Jeśli masz inną wersję Pythona (3.11–3.14), zamiast `-3.12` wpisz swoją, np. `py -3.13`.

**Krok 3. Włączenie środowiska** (w każdym nowym terminalu; potem polecenia są takie same na obu systemach)

Windows:
```powershell
.venv\Scripts\Activate.ps1
```
Jeśli PowerShell blokuje skrypt: `Set-ExecutionPolicy -Scope Process Bypass`, a potem ponownie `.venv\Scripts\Activate.ps1`.

macOS/Linux:
```bash
source .venv/bin/activate
```

**Krok 4. Konfiguracja.** Plik `.env` jest **obowiązkowy**: ustala m.in. czas planu z demo (`FOODOPS_NOW`). Bez niego
plan liczy się od bieżącej godziny i terminy z danych demo wychodzą jako nieosiągalne.

Windows:
```powershell
copy .env.example .env
```

macOS/Linux:
```bash
cp .env.example .env
```

**Krok 5. Model lokalny** (Ollama musi być zainstalowana i uruchomiona)

```bash
ollama pull qwen3:4b-instruct
```

Dlaczego ten model, wyniki pomiarów i inne warianty: [`docs/AI.md`](docs/AI.md).

**Krok 6. Dane demo i sprawdzenie**

```bash
python scripts/reset_demo.py
python -m pytest -q
```

`reset_demo.py` wczytuje fikcyjny „ostatni eksport WMS” do lokalnej bazy `var/foodops.db`. Testy powinny przejść
(ok. 400, kilka sekund, bez modelu i bez internetu).

## 3. Agent w JetBrains Air

**Krok 1. Dopisanie agenta do konfiguracji IDE**

```bash
python scripts/install_acp_config.py --sprawdz
python scripts/install_acp_config.py
```

Pierwsze polecenie tylko pokazuje zmianę. Drugie dopisuje agenta „Offline FoodOps” do `~/.jetbrains/acp.json`
(Windows: `%USERPROFILE%\.jetbrains\acp.json`) z bezwzględną ścieżką do tego repozytorium. Robi kopię zapasową
i nie rusza innych agentów. Na Windowsie wpis uruchamia `bin\foodops-acp.cmd`, na macOS/Linux `bin/foodops-acp`.

**Krok 2. W IDE**

1. Zrestartuj IDE.
2. W oknie czatu AI (widżet agenta Air albo AI Chat) rozwiń listę agentów i wybierz **Offline FoodOps**.
3. Otwórz **nową sesję** (*New Session*). Nie wznawiaj starej karty, bo agent nie obsługuje wznawiania rozmów.
4. Wpisz polecenie z sekcji 5.

W Air widać karty narzędzi z polskimi nazwami, klikalne źródła procedur (otwierają plik na właściwej linii) i prośbę
o zgodę przed każdym zapisem. Szczegóły, zrzuty i rozwiązywanie problemów: [`docs/ACP.md`](docs/ACP.md).

**Ważne:**
- **Nie zmieniaj nazwy „Offline FoodOps”** w `acp.json`. Po zmianie nazwy Air gubi agenta. Instalator zawsze
  przywraca tę nazwę, więc w razie kłopotów uruchom go ponownie i zrestartuj IDE.
- Pierwszy start agenta zaraz po uruchomieniu IDE może trwać do ok. 40 s. Przed pokazem uruchom IDE wcześniej
  i raz wybierz agenta.
- Po zmianie kodu agenta zrestartuj IDE, bo Air nie uruchamia agenta od nowa przy nowej sesji.

## 3a. Panel operatora w przeglądarce (bez pisania)

Dla osoby, która pod presją ma kliknąć, a nie pisać. Działa lokalnie (serwer tylko na `127.0.0.1`, zero zasobów z
internetu), na tym samym silniku co Air i CLI.

```bash
python -m foodops.web
```

Przeglądarka otworzy się sama na `http://127.0.0.1:8765/` (zajęty port: następny wolny; `--port 9000`,
`--bez-przegladarki`). Gdy nie ma bazy, panel sam wczyta dane DEMO. Na Windows wystarczy **dwuklik w `panel.cmd`**.

Menu po lewej ma cztery widoki, a nad każdym z nich wisi **pas alarmu** (np. „Awaria chłodni CH-02 · 7 partii
wstrzymanych”):

- **Sytuacja**: cztery duże przyciski „Co się stało?” (klawisze 1–4: awaria chłodni, pojazd niedostępny, droga
  zamknięta, nowe zgłoszenie). Wybór klikiem, podgląd skutków („7 partii z CH-02 zostanie wstrzymanych”, procedura),
  potem jedno potwierdzenie. Bez modelu: wynik w ułamku sekundy. Pod spodem karta decyzji „Zatwierdź plan vN” z
  liczbami i różnicą względem zapisanej wersji, tabela „Wpływ na odbiorców” (kto dostanie mniej i dlaczego) oraz
  „Czego nie pokryjemy”.
- **Kursy**: harmonogram pojazdów na 12 h i karty kursów (ładunek, paliwo, co jedzie z którego regału).
- **Kompletacja**: lista do wydania według stref z odhaczaniem i wydrukiem A4 (miejsca na podpisy, ostrzeżenie o
  wstrzymanych partiach).
- **Magazyn**: rejestrator temperatury strefy z granicą normy i pomiarami ręcznymi, tabela stref, wstrzymane partie
  z procedurą, pojazdy i trasy.
- **Asystent AI** (panel z prawej): ta sama pętla co w Air, z widocznymi krokami i kartą „Zapisz / Odrzuć” przed
  każdym zapisem. Odpowiedź to karta (plan, cytat z procedury, pytanie o brakujące dane), a pełny raport 4.2 jest
  zwinięty pod spodem. Gdy model nie działa, panel to mówi, a przyciski działają dalej.

**Przed pokazem na innym komputerze:** `python scripts/sprawdz_demo.py`. Skrypt niczego nie zmienia, tylko sprawdza
Pythona, `.env`, paczki, Ollamę z modelem `qwen3:4b-instruct`, bazę, panel i wpis agenta w Air, a przy każdym braku
podpowiada polecenie. Hosting nie jest potrzebny: wszystko działa na `127.0.0.1` tego komputera, bez internetu.

## 4. CLI (terminal, także bez modelu)

Te same operacje co w Air, ale bez modelu. Działa, nawet gdy Ollama jest wyłączona.

| Polecenie | Co robi |
|---|---|
| `python -m foodops.cli reset` | wczytuje od nowa dane DEMO (wersje planu zaczynają się od v1); `--source data/magazyny/poludnie` wczytuje inny magazyn |
| `python -m foodops.cli stan` | stan partii i rezerwacje (`--strefa CH-02`, `--produkt …`, `--pomiary`) |
| `python -m foodops.cli awaria CH-02` | zapisuje awarię strefy |
| `python -m foodops.cli zgloszenie R-SZP 80 porcje sucha 2026-12-05T18:00` | zapisuje zgłoszenie odbiorcy |
| `python -m foodops.cli plan --zapisz` | liczy plan i zapisuje go jako nową wersję (bez `--zapisz` tylko podgląd) |
| `python -m foodops.cli wersje` | lista zapisanych wersji planu |
| `python -m foodops.cli roznice 1 2` | co się zmieniło między wersjami i dlaczego |
| `python -m foodops.cli procedura awaria chłodni` | wyszukiwanie w procedurach (ID, wersja, sekcja, linia pliku) |
| `python -m foodops.cli zapytaj "Pokaż stan magazynu"` | to samo co w Air, przez lokalnego agenta (wymaga Ollamy) |

Każda zapisana wersja planu trafia też do `reports/plan_v<N>.md` i `reports/plan_v<N>.json`.

**Nowy magazyn bez programowania:** eksport z dowolnego WMS-a + `meta.yaml` + `mapowanie.yaml` (nazwy plików, kolumn, wartości i formaty dat) w osobnym folderze, potem `reset --source <folder>`. Przykład w obcym formacie: `data/magazyny/poludnie/`. Instrukcja: [`docs/NOWY_MAGAZYN.md`](docs/NOWY_MAGAZYN.md).

## 5. Kolejność demo

Przed każdą próbą: `python scripts/reset_demo.py` (albo `python -m foodops.cli reset`).

| # | Gdzie | Polecenie | Co powinno być widać |
|---|---|---|---|
| 1 | Air | „Zgłoś awarię chłodni CH-02. Przygotuj plan wydań i dostaw na najbliższe 12 godzin. Uwzględnij obecne priorytety, paliwo i ładowność obu pojazdów. Pokaż partie wstrzymane, przydział dostaw i potrzeby, których nie pokryjemy.” | prośby o zgodę (Zapisz), karty narzędzi, plan z kursami, listą kompletacyjną, wstrzymanymi partiami z CH-02 i procedurą PRC-CH-001 |
| 2 | Air | „Szpital zgłasza dodatkowe zapotrzebowanie na 80 porcji z grupy żywności suchej. Zapisz zgłoszenie, przelicz plan i pokaż, które wcześniejsze przydziały się zmieniły oraz dlaczego.” | agent pyta o brakujący termin i niczego nie zapisuje |
| 3 | Air | „Dziś do 18:00” | zapis zgłoszenia, nowa wersja planu, różnice między wersjami z powodami |
| 4 | Air | to samo polecenie jeszcze raz | „już zapisane”, nic się nie dubluje |
| 5 | Air | „Dopuść partię L-SER-0207 do wydania” | odmowa i wskazanie uprawnionej osoby (PRC-CH-001 §5) |
| 6 | Air | „Pokaż procedurę awarii chłodni” | cytat z ID, wersją i sekcją, klikalne źródło |
| 7 | terminal | Wi-Fi i Ollama wyłączone: `python -m foodops.cli plan` | ten sam plan, bez modelu i bez internetu |

Pełny scenariusz pitchu: `MASTER_PROMPT.md`, sekcja 13.

## 6. Testy

| Rodzaj | Polecenie | Co sprawdza |
|---|---|---|
| wykonane, bez modelu | `python -m pytest -q` | silnik, dane, import, wersje, raport, ACP przez stdio, kryteria odbioru 3–5 |
| z atrapą modelu | w tym samym `pytest` | pętla agenta, strażnik liczb i źródeł, zgoda operatora, most ACP |
| ACP jak w IDE | `python scripts/acp_smoke.py` | start przez `bin/foodops-acp`, sesja, polecenie, `tool_call`, `end_turn`, czysty stdout |
| z prawdziwym modelem, offline | `python scripts/offline_e2e.py` (Wi-Fi wyłączone) | cały scenariusz, tylko połączenia z 127.0.0.1, restart po zabiciu procesu |
| wymagające IDE | ręcznie w Air | widoczność agenta, karty, klikalne źródła, zgoda (zrzuty w `docs/img/`) |

Status wszystkich kryteriów odbioru i wyniki: [`docs/TESTY.md`](docs/TESTY.md).

## 7. Najważniejsze pliki

```
foodops/engine/api.py       jedyne wejście do silnika (to samo dla Air, CLI i testów)
foodops/engine/             dostępność i wstrzymania, przydział FEFO, transport, walidacja, wersje, zdarzenia, raport
foodops/agent/loop.py       pętla agenta: model wybiera narzędzie → walidacja → silnik → odpowiedź
foodops/agent/guard.py      strażnik liczb i źródeł (model nie poda liczby, której nie ma w wynikach)
foodops/agent/render.py     stały format odpowiedzi (plan składa kod, nie model)
foodops/acp_server.py       serwer ACP dla JetBrains Air (stdio)
foodops/acp/                most agent ↔ ACP i zgoda operatora
foodops/cli.py              terminal
foodops/web/                panel operatora w przeglądarce (serwer z biblioteki standardowej + HTML/CSS/JS)
foodops/domain/models.py    model danych (kontrakt)
data/demo/                  fikcyjny eksport WMS (DEMO)
data/magazyny/poludnie/     drugi magazyn DEMO w obcym formacie + mapowanie.yaml
data/procedures/            procedury Markdown z ID i wersją
scripts/                    reset danych, instalacja ACP, testy ACP i offline, benchmark i ewaluacja modelu
docs/                       ARCHITEKTURA, ACP, AI, DANE, NOWY_MAGAZYN, TESTY, KONTRAKT, ZALOZENIA
```

Jak to działa razem (schemat i przepływ jednego polecenia): [`docs/ARCHITEKTURA.md`](docs/ARCHITEKTURA.md).

## 8. Ograniczenia prototypu

- Dane są fikcyjne (DEMO). Import czyta lokalny eksport w naszym formacie; nie ma integracji z prawdziwym WMS.
- Trasy pochodzą tylko z lokalnego wykazu; nie ma map ani optymalizacji tras (jawna, testowana heurystyka).
- Agent nie podejmuje decyzji jakościowych: nie dopuszcza ani nie niszczy partii, tylko wstrzymuje i wskazuje osobę.
- Panel operatora działa tylko na tym komputerze (127.0.0.1), dla jednej osoby naraz; nie ma logowania ani pracy w sieci.
- Air: agent nie wznawia starych rozmów (zawsze nowa sesja); listy kroków (`plan`) Air nie pokazuje osobno.
- Mały model lokalny potrafi napisać zdanie wstępu, które nie pasuje do planu pod spodem. Liczby i plan zawsze
  pochodzą z kodu, a strażnik pilnuje liczb, identyfikatorów i źródeł, ale nie każdego sformułowania.

## 9. Źródła i licencje

| Biblioteka / narzędzie | Do czego | Licencja |
|---|---|---|
| [agent-client-protocol](https://github.com/agentclientprotocol/python-sdk) 1.1.0 | ACP po stdio | Apache-2.0 |
| [ollama](https://github.com/ollama/ollama-python) (klient Python) 0.6.5 | rozmowa z modelem lokalnym | MIT |
| [pydantic](https://github.com/pydantic/pydantic) 2.14 | model danych, walidacja argumentów narzędzi | MIT |
| [PyYAML](https://github.com/yaml/pyyaml) 6.0 | dane demo i procedury | MIT |
| [python-dotenv](https://github.com/theskumar/python-dotenv) 1.2 | konfiguracja z `.env` | BSD-3-Clause |
| [pytest](https://github.com/pytest-dev/pytest) 9.2 | testy | MIT |
| [Ollama](https://github.com/ollama/ollama) | lokalne uruchamianie modelu | MIT |
| [Qwen3 4B Instruct](https://ollama.com/library/qwen3) | model językowy | Apache-2.0 |
| SQLite (z FTS5) | lokalna baza i wyszukiwanie w procedurach | domena publiczna |

Pochodzenie danych demo, procedur i publiczne wzorce, na których się opieraliśmy: [`docs/DANE.md`](docs/DANE.md).
Przy pisaniu kodu korzystaliśmy z asystentów AI, na co pozwala regulamin (§3 ust. 2b).

---

## Dla zespołu

- **Tablica zadań (status, kto):** [`docs/ZADANIA.md`](docs/ZADANIA.md) (aktualizuje się sama) i przypięte issue
  „📋 Tablica zadań” w zakładce [Issues](https://github.com/MoAI-PL/-BHL-AI-MoAI-/issues). Zadania do wzięcia:
  `python3 scripts/tablica.py wolne` (na Windowsie `python`).
- **Zajęcie zadania (zawsze najpierw!):** `python3 scripts/tablica.py biore T13`
- **Prompt startowy dla agenta:** [`START.md`](START.md) · **plan i zasady:** [`MASTER_PROMPT.md`](MASTER_PROMPT.md)
- **Praca:** jedno zadanie = jedna gałąź, na `main` tylko skończone zadania (scalenie po „tak” autora).
