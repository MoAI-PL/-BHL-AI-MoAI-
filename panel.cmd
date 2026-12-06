@echo off
rem Offline FoodOps: panel operatora. Dwuklik na Windows otwiera panel w przegladarce (127.0.0.1, bez internetu).
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Brak .venv. Najpierw: py -3.12 -m venv .venv  oraz  .venv\Scripts\pip install -r requirements.txt
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m foodops.web %*
pause
