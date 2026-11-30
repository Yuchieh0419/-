@echo off
cd /d "%~dp0"
set SEED_DEMO=1

where python >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. Install Python 3 from https://www.python.org/downloads/
  echo Tick "Add python.exe to PATH" during setup, then double-click this file again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up. This needs internet and takes about 1 minute...
  python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -q Flask
)

start "" http://127.0.0.1:5000
".venv\Scripts\python.exe" app.py
pause
