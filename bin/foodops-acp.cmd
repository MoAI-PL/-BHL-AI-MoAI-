@echo off
rem Start agenta Offline FoodOps dla IDE (ACP po stdio), Windows. Nic nie wypisuje na stdout.
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m foodops.acp_server %*
) else (
  echo Offline FoodOps: brak .venv 1>&2
  python -m foodops.acp_server %*
)
