@echo off
rem Lo mismo que ./reel, para usarlo desde PowerShell o el simbolo del sistema: .\reel lista
setlocal
set PYTHONUTF8=1
set HF_HUB_OFFLINE=1
chcp 65001 >nul
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Falta instalar el programa: ejecuta instalar.cmd
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\reel.py" %*
