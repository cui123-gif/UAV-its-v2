@echo off
rem ================================================================
rem  UAV-ITS v2 - one-click stop (Windows 10 / 11)
rem  Kills listeners on 5173 / 8000 / 9000
rem
rem  ENCODING CONTRACT - DO NOT BREAK:
rem    - ASCII only (no Chinese characters, no BOM)
rem    - CRLF line endings
rem  If you need Chinese output, use stop.ps1 instead.
rem ================================================================
setlocal EnableExtensions DisableDelayedExpansion

echo.
echo ================================================================
echo  UAV-ITS v2  one-click stop
echo  Killing listeners on 5173 / 8000 / 9000
echo ================================================================
echo.

call :KillPort 5173
call :KillPort 8000
call :KillPort 9000

echo.
echo  Done.
echo  (ports already free were reported as such above)
echo.
endlocal
pause
exit /b 0

rem ================================================================
rem  KillPort  %1 = port number
rem  Chinese Windows netstat columns:
rem    proto(1) local(2) foreign(3) state(4) PID(5)  ->  tokens=5
rem ================================================================
:KillPort
set "KP_PORT=%~1"
set "KP_HIT=0"
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /C:":%KP_PORT% " ^| findstr /I /C:"LISTENING"') do call :KillPid %%P
if "%KP_HIT%"=="0" (
    echo   [OK] port %KP_PORT% is free - no process found.
)
goto :eof

rem ================================================================
rem  KillPid  %1 = pid
rem  Guards: empty / non-numeric / pid <= 4 (0=Idle, 4=System)
rem ================================================================
:KillPid
set "PID=%~1"
if not defined PID goto :eof
if "%PID%"=="" goto :eof
for /f "delims=0123456789" %%Z in ("%PID%") do goto :eof
if %PID% LEQ 4 goto :eof
echo   Killing PID %PID% on port %KP_PORT% ...
taskkill /PID %PID% /T /F >nul 2>&1
if errorlevel 1 (
    echo   [WARN] taskkill failed for PID %PID% - access denied or already gone.
) else (
    set "KP_HIT=1"
)
goto :eof
