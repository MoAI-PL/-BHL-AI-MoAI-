# Offline FoodOps w JetBrains Air (ACP)

Szybki start jest w [`README.md`](../README.md), sekcja 3. Tu są szczegóły: co jest w repo, jak to działa, co
widać w Air i co robić, gdy coś nie działa.

IDE uruchamia nasz agent jako proces i rozmawia z nim JSON-RPC przez stdin/stdout
(Agent Client Protocol, SDK `agent-client-protocol==1.1.0`, `PROTOCOL_VERSION=1`).
Agent działa lokalnie: bez internetu, bez kluczy, bez konta u dostawcy modelu.

## Co jest w repo

| Plik | Po co |
|---|---|
| `foodops/acp_server.py` | serwer ACP: `initialize`, `session/new`, `session/prompt`, `session/cancel`; polecenie trafia do pętli agenta (T10). |
| `foodops/acp/bridge.py`, `foodops/acp/permission.py` | zamiana zdarzeń pętli agenta na aktualizacje ACP (T10) i prośba o zgodę przed zapisem (T12). |
| `bin/foodops-acp`, `bin/foodops-acp.cmd` | skrypt startowy dla IDE: przechodzi do repo, używa `.venv`, działa z dowolnego katalogu i bez naszego `PATH`. |
| `acp/acp.json.example` | wzór wpisu do konfiguracji IDE. |
| `scripts/install_acp_config.py` | dopisuje nasz wpis do `~/.jetbrains/acp.json` (kopia zapasowa, inne agenty nietknięte, pokazuje różnicę). |
| `tests/test_acp_server.py` | rozmowa przez prawdziwe stdio, anulowanie, nieznana sesja, start skryptu z obcego katalogu, instalator. |

## Konfiguracja (laptop demo)

Najpierw instalacja z [`README.md`](../README.md) (sekcja 2: `.venv`, `.env`, model, dane demo). Potem:

Windows:
```powershell
.venv\Scripts\python scripts\install_acp_config.py --sprawdz   # pokaże, co dopisze
.venv\Scripts\python scripts\install_acp_config.py             # zapis + kopia acp.json.bak-<data>
```

macOS/Linux:
```bash
.venv/bin/python scripts/install_acp_config.py --sprawdz
.venv/bin/python scripts/install_acp_config.py
```

Potem **restart IDE** i wybór agenta:

- **Air in IDEs** (główna ścieżka pokazu): widżet agenta na górnym pasku → **Offline FoodOps** → nowa sesja.
  Plik można też otworzyć z IDE: widżet agenta → *Manage Agents* → *Edit acp.json* (lewy dolny róg).
- **AI Chat** (AI Assistant): okno AI Chat → wybór agenta; plik otwiera *Add Custom Agent*.

Oba korzystają z tego samego pliku `~/.jetbrains/acp.json` (Windows: `%USERPROFILE%\.jetbrains\acp.json`).

```json
{
  "default_mcp_settings": {},
  "agent_servers": {
    "Offline FoodOps": {
      "command": "/ABSOLUTNA/ścieżka/do/repo/bin/foodops-acp",
      "args": [],
      "use_idea_mcp": false,
      "use_custom_mcp": false,
      "env": { "FOODOPS_DB": "/ABSOLUTNA/ścieżka/do/repo/var/foodops.db", "OLLAMA_HOST": "http://127.0.0.1:11434" }
    }
  }
}
```

- Klucz pod `agent_servers` to nazwa widoczna w IDE. `command` musi być ścieżką bezwzględną.
- `args: []`, bo nasz program od razu jest serwerem ACP (nie potrzebuje podkomendy `acp`).
- `use_idea_mcp` / `use_custom_mcp` = `false`: agent pracuje offline na własnych narzędziach i nie potrzebuje
  serwerów MCP z IDE.

## Co sprawdziliśmy w dokumentacji i specyfikacji (różnice wobec planu z MASTER_PROMPT 6.4)

Źródła: JetBrains Air, *Browse, install, and update agents → Add a custom ACP agent*
(https://www.jetbrains.com/help/air/air-in-ides-manage-agents.html), AI Assistant, *Agent Client Protocol*
(https://www.jetbrains.com/help/ai-assistant/acp.html), specyfikacja ACP (https://agentclientprotocol.com).

| Plan | Stan faktyczny | Co zrobiliśmy |
|---|---|---|
| format `agent_servers` + `command`/`args`/`env` | zgodny | bez zmian |
| — | Air dokumentuje też pola agenta `use_idea_mcp`, `use_custom_mcp` | ustawione na `false` |
| „Add Custom Agent” w AI Chat | w Air: *Manage Agents → Edit acp.json*, wybór w widżecie agenta | opisane obie drogi |
| ryzyko licencji (YouTrack LLM-29792, 2026.2) | dokumentacja Air: własne agenty ACP działają **także przy wyłączonym AI w licencji** (`aiEnabled=false`); nie działają tylko przy `allowAir=false` albo gdy polityka organizacji wyłącza „Custom ACP agents” | jeśli Air pokazuje „Air is not available”: utworzyć `acp.json` ręcznie (instalatorem) i zrestartować IDE |
| `initialize` | wersja protokołu: zwracamy swoją (1), nawet gdy klient poda inną | test ręczny: klient z wersją 7 dostaje 1 |
| `session/prompt` | tylko w sesji z `session/new` | nieznana sesja = błąd `-32602` (test) |
| `session/cancel` | tura kończy się `stopReason: cancelled` | test |

Czego jeszcze **nie** ma (zaplanowane): komendy `available_commands_update`, tryby sesji (T36).

## ACP ↔ agent (T10)

`session/prompt` uruchamia pętlę agenta (`foodops/agent/loop.py`, T19) w osobnym wątku. Zamianę zdarzeń pętli na
aktualizacje ACP robi `foodops/acp/bridge.py`. Każda sesja ACP ma własną rozmowę (`Session`: historia, ostatni plan).

| Co robi agent | Aktualizacja ACP | Treść |
|---|---|---|
| zaczyna narzędzie | `tool_call` | polski `title` („Szukam w procedurach”, „Obliczenie planu”, „Zapis zdarzenia”…), `kind` `read` / `search` / `edit` / `think`, `rawInput` = argumenty po kontroli strażnika |
| kończy narzędzie | `tool_call_update` | `completed` / `failed`, krótki wynik po polsku (np. „Plan v2: kursy: 3, braki: 2, wstrzymane partie: 4.”), `locations`: bezwzględna ścieżka + linia fragmentu procedury, a po zapisie planu `reports/plan_v<N>.md` (gdy raport T23 istnieje) |
| kolejne kroki | `plan` | lista kroków (jeden krok = jedno narzędzie) z ich statusem |
| odpowiedź | `agent_message_chunk` | tekst w formacie 4.2 z kodu (`render.py`), zdania modelu po kontroli strażnika (T20) |

- **Anulowanie** (`session/cancel`): pętla nie zaczyna kolejnego narzędzia, tura kończy się `cancelled`, a agent
  pisze, co zdążył zapisać („Przerwano na prośbę operatora. W tej turze nic nie zapisano.”). Narzędzie, które już
  trwa, kończy się (zapis w SQLite jest jedną transakcją, nie przerywamy go w połowie).
- **Błąd**: stan wykonania i lista zapisanych zmian zamiast wyjątku; model wyłączony → komunikat z podpowiedzią CLI.
- **„Pokaż procedurę …”** i pytania o zasady obsługuje kod bez modelu (router T20): karta „Szukam w procedurach”
  z klikalnym źródłem i dosłowny cytat z ID, wersją i sekcją.
- Testy: `tests/test_acp_bridge.py` (w procesie, atrapa modelu i podstawiony plan, w tym format 4.2, pytanie
  o termin, anulowanie, błąd) i `tests/test_acp_server.py` (prawdziwe stdio, tymczasowa baza demo).

### Zgoda operatora przed zapisem (T12)

Przed zapisem zdarzenia (`record_event`), zgłoszenia (`record_request`) i wersji planu (`save_plan`) agent wysyła
`session/request_permission` (`foodops/acp/permission.py`) z opcjami **„Zapisz”** (`allow_once`) i **„Odrzuć”**
(`reject_once`) oraz podglądem zmiany **w tytule** (Air pokazuje w prośbie tylko tytuł, treść karty nie jest
widoczna), np. „Zapisać zdarzenie: awaria strefy CH-02 (zgłasza: operator)?” albo „Zapisać plan jako nową wersję?
Kursy: 4, braki: 4, wstrzymane partie: 0. Stan magazynu się nie zmienia.”

Sprawdzone w Air (PyCharm 2026.3, Windows): prośba z przyciskami Zapisz / Odrzuć (`docs/img/acp-air-zgoda.png`),
po „Odrzuć” karta „Skipped” i odpowiedź „Operator odrzucił zapis. Niczego nie zmieniono.”
(`docs/img/acp-air-odrzucone.png`); w bazie 0 nowych zdarzeń, w `audit_log` wpis `zgoda` z ok = 0.

- **Odrzuć** = silnik nie dostaje wywołania, baza bez zmian, wpis `zgoda` (ok = 0) w `audit_log`; tura kończy się
  od razu („Operator odrzucił zapis. Niczego nie zmieniono.”) i agent mówi, co zapisał wcześniej w tej turze.
- **Zapisz** = wpis `zgoda` (ok = 1) w dzienniku i zwykły zapis.
- Anulowanie tury w czasie pytania albo brak odpowiedzi przez 15 min = odrzucenie (bezpiecznie: nic nie zapisujemy).
- Gdy zapisu i tak nie będzie (np. zgłoszenie bez terminu), agent nie pyta o zgodę, tylko o brakujące dane.
- CLI nie pyta: tam polecenie operatora (`awaria`, `zgloszenie`) jest już decyzją.
- Testy: `tests/test_zgoda_operatora.py` (m.in. odrzucenie na prawdziwej bazie demo niczego nie zmienia).

### Co faktycznie widać w Air (PyCharm 2026.3, Windows, 2026-12-05)

Zrzuty: `docs/img/acp-air-procedura.png` (procedura), `docs/img/acp-air-plan.png` (plan 4.2).

| Wysyłamy | Air pokazuje | Co z tym zrobiliśmy |
|---|---|---|
| `tool_call` z `locations` | kartę **„Read PRC-CH-001.md”** z klikalnym plikiem; nasz tytuł („Szukam w procedurach”) zastępuje nazwą pliku | źródło jest też w tekście odpowiedzi (`PRC-CH-001.md:95`), klikalne |
| odpowiedź tekstowa | renderuje jako **Markdown**: pojedyncze `
` i wcięcia znikały, plan 4.2 zlewał się w jeden akapit | `bridge.for_ide()`: twarde łamanie linii i wcięcia ze spacji niełamiących (test) |
| `plan` (kroki) | nie widać osobnej listy; Air zwija karty narzędzi w jeden wiersz („Edited 1 file, used 1 tool”, rozwijany) | kroki są w kartach narzędzi, a wynik w tekście |
| `kind: edit` (zapis wersji planu) | liczony jako „edited file” | bez zmian: to faktycznie zapis |

**Przed pokazem:**
- **Plik `.env` musi istnieć** (`cp .env.example .env`). Bez niego czas planu to zegar systemowy, a nie `FOODOPS_NOW`
  z demo, więc wieczorem wszystkie terminy wychodzą jako „nieosiągalne” (`BRAK_CZASU_W_HORYZONCIE`).
- **Air nie restartuje agenta przy nowej sesji.** Po zmianie kodu agenta trzeba zrestartować IDE (albo zamknąć
  proces `foodops.acp_server`), inaczej odpowiada stara wersja.
- **Po restarcie IDE otwórz nową sesję** (*New Session*), a nie starą kartę. Air próbuje wznowić starą rozmowę,
  a my nie obsługujemy wznawiania (`loadSession: false`), więc pokazuje „The agent could not start”.
- `python scripts/reset_demo.py` przed pokazem, żeby wersje planu zaczynały się od v1.
- **Naprawione w T37:** raport i lista zmian pokazują nazwy odbiorców i produktów (słowniki z `get_inventory`);
  zdanie modelu przeczące planowi („nie ma braków”, gdy plan ma braki lub wstrzymania) strażnik zastępuje faktami;
  „pytanie + Przelicz plan” liczy plan nawet, gdy model sam nie wywoła `compute_plan`; odpowiedź operatora na
  pytanie o brakujące dane (np. „Termin: dziś do 18:00.”) łączy się z poprzednim poleceniem, więc zgłoszenie
  szpitala zapisuje się z ilością i grupą z wcześniejszej wypowiedzi, a plan przelicza się do następnej wersji.

## Zasady, których pilnuje kod i testy

- **stdout należy wyłącznie do protokołu.** Żadnego `print()` w serwerze; logi na stderr i do `var/log/acp.log`.
- Odpowiedź na `initialize` bez ładowania modelu: ok. 0,25 s (pierwsze uruchomienie ok. 1,5 s, kompilacja `.pyc`).
- Po zamknięciu stdin przez IDE proces kończy się sam (kod 0), nie zostaje osierocony.
- Każda tura kończy się `end_turn`, także po błędzie w obsłudze (komunikat + szczegóły w logu).
- Deklarujemy uczciwie: tylko tekst (`image`, `audio`, `embeddedContext` = false), bez `loadSession`, bez logowania.

## Test w prawdziwym IDE (2026-12-05, PyCharm 2026.2.3, macOS)

- Po `install_acp_config.py` i starcie IDE agent **Offline FoodOps** jest na liście *Agents* w oknie czatu
  (obok Claude Agent, Codex, Copilot, Junie). Zrzut: `docs/img/acp-pycharm-wybor-agenta.jpg`.
- Po wybraniu agenta IDE uruchomiło `bin/foodops-acp` (ścieżka ze spacją działa) i przeszło `initialize`
  (klient `JetBrains.PyCharm`, protokół 1) oraz `session/new`. Dowód w `var/log/acp.log`.
- **Pierwszy start zaraz po uruchomieniu IDE trwał ok. 40 s** (import bibliotek przy obciążonym dysku, gdy IDE
  indeksuje); kolejne starty ok. 0,25 s. **Przed pokazem: uruchomić IDE wcześniej i raz wybrać agenta**, żeby
  rozgrzać proces.
- Wysłanie polecenia w czacie zostało do sprawdzenia ręcznie (przebieg tury jest pokryty testem przez stdio).

## Sprawdzenie bez IDE

```bash
.venv/bin/pytest -q tests/test_acp_server.py
```

Oraz pełna rozmowa przez skrypt startowy, jak w IDE (kryterium odbioru 2):

```bash
python scripts/acp_smoke.py                                   # bez modelu: cytat z procedury
python scripts/acp_smoke.py --prompt "Przygotuj plan wydań na 12 godzin"   # przez model
```

## Gdy coś nie działa

- **Agenta nie ma na liście:** poprawność JSON (`python -m json.tool ~/.jetbrains/acp.json`), restart IDE.
- **Nie zmieniaj nazwy klucza „Offline FoodOps” po pierwszym użyciu.** Zgłoszenie AIR-7202: po zmianie nazwy
  klucza Air potrafi pokazywać „no agent”, choć proces startuje poprawnie. Dlatego nazwa jest zablokowana:
  `scripts/install_acp_config.py` zawsze zapisuje wpis pod „Offline FoodOps”, a wpis pod zmienioną nazwą usuwa
  (z ostrzeżeniem). Naprawa: uruchomić instalator ponownie i zrestartować IDE.
- **Agent nie startuje:** `var/log/acp.log` (jest `start` i `initialize`?), prawo wykonania
  `chmod +x bin/foodops-acp`, czy istnieje `.venv`. Logi po stronie IDE: akcja *Get ACP Logs*
  (Help → Find Action).
- **Windows:** instalator wpisuje `bin\foodops-acp.cmd` (sprawdzone w PyCharm 2026.3 na Windows 11). Gdyby IDE
  nie uruchamiało pliku `.cmd` bezpośrednio: `"command": "cmd.exe"`, `"args": ["/c", "C:\\...\\bin\\foodops-acp.cmd"]`.
  **Pokaz idzie na Windowsie.**
- **Brak IDE lub Air w czasie demo:** ten sam przepływ daje CLI (`python -m foodops.cli`).

## Zrzuty ekranu

| Plik | Co pokazuje |
|---|---|
| `docs/img/acp-pycharm-wybor-agenta.jpg` | agent na liście agentów (PyCharm 2026.2.3, macOS) |
| `docs/img/acp-air-procedura.png` | cytat procedury z klikalnym źródłem (Windows) |
| `docs/img/acp-air-plan.png` | plan w formacie 4.2 (Windows) |
| `docs/img/acp-air-zgoda.png` | prośba o zgodę przed zapisem: Zapisz / Odrzuć |
| `docs/img/acp-air-odrzucone.png` | po „Odrzuć”: nic nie zapisano |
