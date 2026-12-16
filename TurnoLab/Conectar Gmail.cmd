@echo off
cd /d "%~dp0"
"runtime\python.exe" -B gmail_sender.py
pause
