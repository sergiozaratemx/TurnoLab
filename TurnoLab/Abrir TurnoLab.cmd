@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="--prueba" (
  "runtime\python.exe" -B -m unittest -v
  exit /b
)
if exist "runtime\python.exe" (
  "runtime\python.exe" -B server.py --port 0 --aula --abrir
) else (
  python -B server.py --port 0 --aula --abrir
)
if errorlevel 1 pause
