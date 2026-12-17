@echo off
setlocal
cd /d "%~dp0"
docker compose up -d --build --wait
if errorlevel 1 (
  echo Revisa Docker Desktop, la conexion inicial y el puerto 18091.
  pause
  exit /b 1
)
if /i "%~1" NEQ "--sin-navegador" start "" "http://127.0.0.1:18091/"
