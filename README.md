# FoodOps

Lokalny agent AI, który pomaga zaplanować wydania i dostawy żywności podczas utraty łączności — np. wskutek burzy, blackoutu lub cyberataku.

FoodOps wskazuje:

- 📦 co wydać i z której partii,
- 🏥 komu dostarczyć żywność,
- 🚚 którym pojazdem wykonać dostawę,
- ⚠️ których potrzeb nie uda się pokryć i dlaczego.

**Liczy kod, nie model.** Silnik wylicza plan i sprawdza jego wykonalność. Model wybiera narzędzia, dopytuje o brakujące informacje i wyjaśnia wyniki.

Projekt powstał na **12. BEST Hacking League**, w kategorii AI — zadanie JetBrains. Wszystkie dane są **fikcyjne (DEMO)**.

## 📸 Jak wygląda

| Plan w JetBrains Air | Zgoda operatora przed zapisem |
|---|---|
| ![Plan wydań w Air](docs/img/acp-air-plan.png) | ![Zgoda operatora](docs/img/acp-air-zgoda.png) |

![Panel operatora po awarii chłodni CH-02](docs/img/panel-operatora.png)

## 🚀 Szybki start

Do uruchomienia podstawowego CLI potrzebujesz **Pythona 3.11–3.14**. Model i Ollama są potrzebne do rozmowy z agentem.

Internet jest potrzebny podczas instalacji bibliotek i pobierania modelu. Po przygotowaniu środowiska aplikacja działa bez internetu.

### 1. Pobierz projekt

```bash
git clone https://github.com/MoAI-PL/-BHL-AI-MoAI-.git foodops
cd foodops
```

### 2. Przygotuj środowisko

**Windows — PowerShell:**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Jeśli PowerShell blokuje aktywację, wykonaj poniższe polecenie i ponów aktywację:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

> ⚙️ Plik `.env` jest wymagany do odtworzenia scenariusza demo. Ustawienie `FOODOPS_NOW` zapewnia zgodność czasu planu z terminami w danych demonstracyjnych.

### 3. Wczytaj dane i zobacz pierwszy plan

```bash
python scripts/reset_demo.py
python -m foodops.cli stan
python -m foodops.cli plan
```

Plan można przygotować bez uruchamiania modelu.

## 🤖 Agent AI w JetBrains Air

### Przygotuj model

Zainstaluj i uruchom [Ollamę](https://ollama.com), a następnie pobierz model:

```bash
ollama pull qwen3:4b-instruct
```

### Dodaj agenta do IDE

W aktywnym środowisku projektu wykonaj:

```bash
python scripts/install_acp_config.py --sprawdz
python scripts/install_acp_config.py
```

Pierwsze polecenie pokazuje planowaną zmianę. Drugie dodaje agenta do konfiguracji JetBrains ACP i tworzy kopię zapasową.

Następnie:

1. Zrestartuj IDE.
2. W Air lub AI Chat wybierz agenta **Offline FoodOps** — pod taką nazwą jest obecnie rejestrowany.
3. Otwórz nową sesję.
4. Wpisz: „Przygotuj plan wydań i dostaw na 12 godzin”.

Przed zapisem danych agent prosi operatora o zgodę.

> Po zmianach kodu agenta zrestartuj IDE. Wznawianie poprzednich sesji nie jest obsługiwane.

Szczegóły konfiguracji i rozwiązywanie problemów: [Agent w JetBrains Air](docs/ACP.md).

## 🖥️ Panel operatora w przeglądarce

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

## 📦 Przykład użycia w terminalu

Pokaż stan magazynu:

```bash
python -m foodops.cli stan
```

Zapisz awarię chłodni:

```bash
python -m foodops.cli awaria CH-02
```

Przelicz plan i zapisz nową wersję:

```bash
python -m foodops.cli plan --zapisz
```

Zapisane raporty znajdziesz w `reports/` jako pliki Markdown i JSON.

### Przydatne polecenia

| Polecenie | Działanie |
|---|---|
| `python -m foodops.cli wersje` | Lista zapisanych planów |
| `python -m foodops.cli roznice 1 2` | Porównanie dwóch wersji |
| `python -m foodops.cli procedura awaria chłodni` | Wyszukiwanie procedury |
| `python -m foodops.cli zapytaj "Pokaż stan magazynu"` | Rozmowa z lokalnym agentem; wymaga Ollamy |

> 🔄 `python scripts/reset_demo.py` ponownie wczytuje dane demo i resetuje wersje planów. Użyj go przed rozpoczęciem nowego pokazu.

## 🧪 Testy

Testy bez modelu i bez internetu:

```bash
python -m pytest -q
```

Sprawdzenie uruchamiania i komunikacji ACP:

```bash
python scripts/acp_smoke.py
```

Pełny scenariusz z lokalnym modelem:

```bash
python scripts/offline_e2e.py
```

Zakres testów i wyniki: [Dokumentacja testów](docs/TESTY.md).

## 🗂️ Struktura projektu

```text
foodops/
├── engine/       # planowanie, walidacja, wersje i raporty
├── agent/        # pętla agenta, narzędzia i kontrola odpowiedzi
├── acp/          # komunikacja z Air i zgoda operatora
├── web/          # lokalny panel operatora w przeglądarce
├── domain/       # modele danych
├── data_import/  # import eksportów magazynowych
├── db/           # SQLite i schemat bazy
├── kb/           # wyszukiwanie procedur
└── llm/          # klient lokalnego modelu

data/             # dane demonstracyjne i procedury
docs/             # dokumentacja
scripts/          # narzędzia pomocnicze i ewaluacja
tests/            # testy i scenariusze
reports/          # generowane raporty
```

Air, panel operatora i CLI korzystają ze wspólnego silnika przez `foodops/engine/api.py`.

## 📚 Dokumentacja

| Temat | Dokument |
|---|---|
| Architektura i przepływ danych | [ARCHITEKTURA.md](docs/ARCHITEKTURA.md) |
| Agent w JetBrains Air | [ACP.md](docs/ACP.md) |
| Model, benchmarki i ewaluacja | [AI.md](docs/AI.md) |
| Dane demonstracyjne | [DANE.md](docs/DANE.md) |
| Podłączenie nowego magazynu | [NOWY_MAGAZYN.md](docs/NOWY_MAGAZYN.md) |
| Kontrakt danych i API | [KONTRAKT.md](docs/KONTRAKT.md) |
| Testy i kryteria odbioru | [TESTY.md](docs/TESTY.md) |
| Założenia planowania | [ZALOZENIA.md](docs/ZALOZENIA.md) |
| Plan hackathonu i scenariusz prezentacji | [MASTER_PROMPT.md](MASTER_PROMPT.md) |

## ⚠️ Ograniczenia prototypu

- Dane są fikcyjne. Projekt nie jest zintegrowany z rzeczywistym systemem WMS.
- Planowanie wykorzystuje lokalny wykaz tras i heurystykę.
- Agent może wstrzymać partię i wskazać procedurę. Nie podejmuje decyzji o jej dopuszczeniu ani zniszczeniu.
- Zapis planu nie zmniejsza stanów magazynowych.
- Panel operatora działa lokalnie (127.0.0.1), dla jednej osoby naraz; nie ma logowania ani pracy w sieci.
- Kontrola odpowiedzi modelu obejmuje liczby, identyfikatory i źródła, ale nie gwarantuje poprawności każdego sformułowania.

## 📄 Biblioteki i licencje

| Biblioteka | Zastosowanie | Licencja |
|---|---|---|
| agent-client-protocol | Komunikacja ACP | Apache-2.0 |
| ollama | Klient lokalnego modelu | MIT |
| pydantic | Modele i walidacja danych | MIT |
| PyYAML | Odczyt danych YAML | MIT |
| python-dotenv | Konfiguracja `.env` | BSD |
| pytest | Testy | MIT |

Wersje zależności są zapisane w [requirements.txt](requirements.txt).
