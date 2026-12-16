@echo off
cd /d "%~dp0"
"runtime\python.exe" -B mobile.py --wifi --abrir
pause
