@echo off
setlocal
cd /d "%~dp0"
docker compose up -d --wait
if errorlevel 1 (
  echo Inicia Docker Desktop y revisa el puerto 18091.
  pause
  exit /b 1
)
"TurnoLab\runtime\python.exe" -B TurnoLab\docker_tunnel.py
pause
