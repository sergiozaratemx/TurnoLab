@echo off
cd /d "%~dp0"
"runtime\python.exe" -B local_config.py
pause
