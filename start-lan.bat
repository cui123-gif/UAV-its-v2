@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0docker-demo.ps1" -Lan %*
if errorlevel 1 (
  pause
  exit /b 1
)
if "%~1"=="" pause
