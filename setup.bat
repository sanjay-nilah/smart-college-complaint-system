@echo off
cd /d "%~dp0"

echo Creating virtual environment...
if not exist venv python -m venv venv

echo Installing Flask and MySQL connector...
venv\Scripts\python.exe -m pip install flask mysql-connector-python

if not exist static\uploads mkdir static\uploads
if not exist templates mkdir templates

echo.
echo Setup complete. Now start MySQL in XAMPP and double-click run.bat
pause
