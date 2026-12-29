@echo off
rem ================================================================
rem  UAV-ITS v2 - one-click start (Windows 10 / 11)
rem  backend :9000   ai-service :8000   frontend :5173
rem
rem  ENCODING CONTRACT - DO NOT BREAK:
rem    - ASCII only (no Chinese characters, no BOM)
rem    - CRLF line endings
rem  cmd.exe decodes this file using the console code page (936 on
rem  Chinese Windows). UTF-8 bytes or LF-only endings corrupt the
rem  parse and produce errors like:
rem    'indstr' is not recognized as an internal or external command
rem  If you need Chinese output, use start.ps1 instead.
rem ================================================================
setlocal EnableExtensions DisableDelayedExpansion

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "AISVC=%ROOT%ai-service"
set "FRONTEND=%ROOT%frontend"

echo.
echo ================================================================
echo  UAV-ITS v2  one-click start
echo  backend :9000 ^| ai-service :8000 ^| frontend :5173
echo ================================================================

rem ---------------- 1/5  free the three ports ----------------
echo.
echo [1/5] Freeing ports 9000 / 8000 / 5173 ...
call :KillPort 9000
call :KillPort 8000
call :KillPort 5173

rem ---------------- 2/5  MySQL service ----------------
echo.
echo [2/5] Checking MySQL service ...
set "MYSQL_SVC="
for %%S in (MySQL MySQL80 MySQL90 MySQL95 MySQL57 MySQL81) do call :PickService %%S
if not defined MYSQL_SVC (
    echo   [WARN] No MySQL service found. Tried: MySQL MySQL80 MySQL90 MySQL95
    echo          Backend may fail if the database is unreachable.
) else (
    sc query "%MYSQL_SVC%" | findstr /I /C:"RUNNING" >nul
    if errorlevel 1 (
        echo   Starting service "%MYSQL_SVC%" ...
        net start "%MYSQL_SVC%" >nul 2>&1
        if errorlevel 1 (
            echo   [WARN] Could not start "%MYSQL_SVC%".
            echo          Run this script as Administrator, or start it manually.
            echo          Continuing anyway - frontend and ai-service do not need it.
        ) else (
            echo   [OK] Service "%MYSQL_SVC%" started.
        )
    ) else (
        echo   [OK] Service "%MYSQL_SVC%" is already running.
    )
)

rem ---------------- 3/5  backend virtualenv ----------------
echo.
echo [3/5] Checking backend virtualenv ...
if not exist "%BACKEND%\.venv\Scripts\python.exe" (
    echo   First run: creating venv and installing requirements ...
    pushd "%BACKEND%"
    python -m venv .venv
    if errorlevel 1 (
        echo   [ERROR] "python -m venv" failed. Is python on PATH?
        echo           Try: where python
        popd
        pause
        exit /b 1
    )
    call "%BACKEND%\.venv\Scripts\python.exe" -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
    call "%BACKEND%\.venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    popd
) else (
    echo   [OK] backend\.venv found, skipping install.
)

rem ---------------- 4/5  start backend + ai-service ----------------
echo.
echo [4/5] Starting backend and ai-service ...

start "UAV-ITS Backend :9000" /D "%BACKEND%" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 9000 --reload --reload-dir app"

if exist "%ROOT%.training-venv\Scripts\python.exe" (
    set "AIPY=..\.training-venv\Scripts\python.exe"
) else if exist "%AISVC%\.venv\Scripts\python.exe" (
    set "AIPY=.venv\Scripts\python.exe"
) else (
    set "AIPY=python"
)
start "UAV-ITS AI-Service :8000" /D "%AISVC%" cmd /k "%AIPY% -m uvicorn app:app --host 127.0.0.1 --port 8000"

echo   Waiting for port 9000 ...
call :WaitPort 9000 30
echo   Waiting for port 8000 ...
call :WaitPort 8000 30

rem ---------------- 5/5  frontend ----------------
echo.
echo [5/5] Starting frontend ...
if not exist "%FRONTEND%\node_modules" (
    echo   First run: npm install ...
    pushd "%FRONTEND%"
    call npm install
    if errorlevel 1 (
        echo   [ERROR] npm install failed.
        popd
        pause
        exit /b 1
    )
    popd
) else (
    echo   [OK] frontend\node_modules found, skipping install.
)
start "UAV-ITS Frontend :5173" /D "%FRONTEND%" cmd /k "npm run dev"

echo   Waiting for port 5173 ...
call :WaitPort 5173 30

echo.
echo ================================================================
echo  Started. Open:
echo    Frontend       http://127.0.0.1:5173/
echo    Backend docs   http://127.0.0.1:9000/docs
echo    AI health      http://127.0.0.1:8000/health
echo ================================================================
echo  To shut down: close the three windows, or run stop.bat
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
    echo   [OK] port %KP_PORT% is free - nothing to kill.
)
goto :eof

rem ================================================================
rem  KillPid  %1 = pid
rem  Guards: empty / non-numeric / pid <= 4 (0=Idle, 4=System)
rem  /T also kills children (vite esbuild, uvicorn reload subprocesses)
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

rem ================================================================
rem  PickService  %1 = candidate service name
rem  Sets MYSQL_SVC to the first candidate that exists.
rem ================================================================
:PickService
if defined MYSQL_SVC goto :eof
sc query "%~1" >nul 2>&1
if not errorlevel 1 set "MYSQL_SVC=%~1"
goto :eof

rem ================================================================
rem  WaitPort  %1 = port, %2 = max seconds (default 30)
rem  Polls once per second; returns as soon as it is LISTENING.
rem  ping -n 2 instead of timeout: timeout exits immediately when
rem  stdin is redirected.
rem ================================================================
:WaitPort
set "WP_PORT=%~1"
set "WP_MAX=%~2"
if "%WP_MAX%"=="" set "WP_MAX=30"
set /a WP_N=0
:WaitPortLoop
netstat -ano | findstr /C:":%WP_PORT% " | findstr /I /C:"LISTENING" >nul
if not errorlevel 1 (
    echo   [OK] port %WP_PORT% is listening.
    goto :eof
)
set /a WP_N+=1
if %WP_N% GEQ %WP_MAX% (
    echo   [WARN] port %WP_PORT% did not come up within %WP_MAX% seconds.
    echo          Check the corresponding window for errors.
    goto :eof
)
ping -n 2 127.0.0.1 >nul
goto :WaitPortLoop
