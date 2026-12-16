@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; $f=New-Object System.Windows.Forms.OpenFileDialog; $f.Filter='Google OAuth|*.json'; $f.InitialDirectory=Join-Path $HOME Downloads; if($f.ShowDialog() -eq 'OK'){ $c=Get-Content -Raw -LiteralPath $f.FileName | ConvertFrom-Json; if($c.installed.client_id -like '*.apps.googleusercontent.com' -and $c.installed.client_secret){ $d=Join-Path $env:LOCALAPPDATA 'TurnoLab'; New-Item -Force -ItemType Directory -Path $d | Out-Null; Copy-Item -LiteralPath $f.FileName -Destination (Join-Path $d 'google.json'); Write-Host 'Google configurado.' }else{ Write-Host 'Selecciona un cliente de escritorio.' } }"
pause
