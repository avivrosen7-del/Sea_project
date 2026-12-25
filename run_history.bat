@echo off
REM One-click launcher: open the HTML history page (doesn't fetch new data)
cd /d "%~dp0"
"venv\Scripts\python.exe" history.py --html
if errorlevel 1 pause
