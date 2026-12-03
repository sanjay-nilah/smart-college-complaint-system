@echo off
cd /d "%~dp0"
echo Starting the project at http://127.0.0.1:5000
echo Press Ctrl + C in this window to stop.
venv\Scripts\python.exe app.py
pause
