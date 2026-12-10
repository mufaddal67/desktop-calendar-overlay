@echo off
REM Start the Desktop Calendar overlay on Windows.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo First run: installing the packages...
    py -3 -m venv .venv && ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

start "" ".venv\Scripts\pythonw.exe" "src\main.py"
