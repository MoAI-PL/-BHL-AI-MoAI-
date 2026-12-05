# Offline FoodOps w JetBrains AI Chat / Air (ACP), T08

IDE uruchamia nasz agent jako proces i rozmawia z nim JSON-RPC przez stdin/stdout
(Agent Client Protocol, SDK `agent-client-protocol==1.1.0`, `PROTOCOL_VERSION=1`).
Agent działa lokalnie: bez internetu, bez kluczy.

## Co jest w repo

| Plik | Po co |
|---|---|
| `foodops/acp_server.py` | serwer ACP: `initialize`, `session/new`, `session/prompt`, `session/cancel`. W T08 echo + jedno udawane narzędzie; T10 podepnie pętlę agenta. |
| `bin/foodops-acp`, `bin/foodops-acp.cmd` | skrypt startowy dla IDE: przechodzi do repo, używa `.venv`, działa z dowolnego katalogu i bez naszego `PATH`. |
| `acp/acp.json.example` | wzór wpisu do konfiguracji IDE. |
| `scripts/install_acp_config.py` | dopisuje nasz wpis do `~/.jetbrains/acp.json` (kopia zapasowa, inne agenty nietknięte, pokazuje różnicę). |
| `tests/test_acp_server.py` | rozmowa przez prawdziwe stdio, start skryptu z obcego katalogu, instalator konfiguracji. |

Zasada: **stdout należy wyłącznie do protokołu.** Żadnego `print()` w serwerze; logi idą na stderr
i do `var/log/acp.log`. Test pilnuje, żeby `print(` nie pojawił się w `acp_server.py`.

## Konfiguracja (laptop demo)

```bash
python3 -m venv .venv && .venv/bin/pip install -e .   # jeśli jeszcze nie ma .venv
python scripts/install_acp_config.py --sprawdz          # pokaże, co dopisze
python scripts/install_acp_config.py                    # zapis + kopia acp.json.bak-<data>
```

Potem: restart IDE → okno **AI Chat** → wybór agenta **Offline FoodOps**
(albo ręcznie: AI Chat → *Add Custom Agent*, wkleić wpis z `acp/acp.json.example` z poprawioną ścieżką).

Format pliku `~/.jetbrains/acp.json` (zgodny z dokumentacją JetBrains, *AI Assistant → Agent Client Protocol*,
https://www.jetbrains.com/help/ai-assistant/acp.html):

```json
{
  "default_mcp_settings": {},
  "agent_servers": {
    "Offline FoodOps": {
      "command": "/ABSOLUTNA/ścieżka/do/repo/bin/foodops-acp",
      "args": [],
      "env": { "FOODOPS_DB": "/ABSOLUTNA/ścieżka/do/repo/var/foodops.db", "OLLAMA_HOST": "http://127.0.0.1:11434" }
    }
  }
}
```

`command` musi być ścieżką bezwzględną (IDE nie zna naszego katalogu ani `PATH`).

## Sprawdzenie bez IDE

```bash
.venv/bin/pytest -q tests/test_acp_server.py
```

Oczekiwane w IDE po wpisaniu dowolnego polecenia: karta narzędzia „Odczyt zapasów (test połączenia)”
przechodzi w stan *completed*, potem odpowiedź „Offline FoodOps działa lokalnie. Otrzymałem: …”.

## Ryzyka i co robić

- **Agent nie pojawia się w AI Chat:** restart IDE; sprawdzić `var/log/acp.log` (jest wpis `start` i `initialize`?);
  sprawdzić, czy `bin/foodops-acp` ma prawo wykonania (`chmod +x`).
- **Licencja / wersja IDE:** zgłoszenie YouTrack LLM-29792 opisuje blokadę własnych agentów ACP w IntelliJ 2026.2
  dla części licencji. Zapytać mentorów JetBrains (T07), na jakiej wersji i licencji pokazujemy demo.
- **Brak IDE w czasie demo:** ten sam przepływ daje CLI (`python -m foodops.cli`), więc demo nie zależy od ACP.

## Do zrobienia ręcznie (zespół)

Test w IDE na laptopie demo Kamila i zrzut ekranu do `docs/img/acp-air.png`.
