@echo off
cd /d "%~dp0"
"backend\.venv\Scripts\python.exe" -X utf8 deploy\configure_integrations.py
pause

