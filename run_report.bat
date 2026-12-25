@echo off
REM One-click launcher: start the web app and open the home page
cd /d "%~dp0"
"venv\Scripts\python.exe" main.py
if errorlevel 1 pause
