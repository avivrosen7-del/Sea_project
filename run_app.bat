@echo off
REM One-click launcher: start the local web app and open it in the browser
cd /d "%~dp0"
"venv\Scripts\python.exe" app.py
if errorlevel 1 pause
