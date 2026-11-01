@echo off
rem ================================================================
rem  UAV-ITS v2 - launcher for stop.ps1 (Chinese output)
rem  ASCII only + CRLF. Double-click this to run stop.ps1.
rem ================================================================
setlocal
powershell.exe -NoProfile -NoLogo -ExecutionPolicy Bypass -File "%~dp0stop.ps1"
endlocal
