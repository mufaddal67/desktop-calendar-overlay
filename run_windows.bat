@echo off
setlocal enabledelayedexpansion
title Desktop Calendar
cd /d "%~dp0"

echo Desktop Calendar
echo.

REM ---------- 1. find a Python 3 to build the environment with ----------
set "PYCMD="
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3"
if not defined PYCMD (
    python -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD (
    python3 -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PYCMD=python3"
)
if not defined PYCMD (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if exist "%%~fD\python.exe" set "PYCMD=%%~fD\python.exe"
    )
)
if not defined PYCMD (
    echo Python 3 was not found on this PC.
    echo.
    echo Install Python from https://www.python.org/downloads/windows/
    echo Tick "Add python.exe to PATH" in the first installer screen,
    echo then run this file again.
    echo.
    pause
    exit /b 1
)

REM ---------- 2. make the private environment ----------
set "VPY=%~dp0.venv\Scripts\python.exe"
set "VPYW=%~dp0.venv\Scripts\pythonw.exe"

if not exist "%VPY%" (
    echo First run: creating the Python environment...
    %PYCMD% -m venv "%~dp0.venv"
)
if not exist "%VPY%" (
    echo Removing the broken .venv folder and trying once more...
    if exist "%~dp0.venv" rmdir /s /q "%~dp0.venv"
    %PYCMD% -m venv "%~dp0.venv"
)
if not exist "%VPY%" (
    echo.
    echo Could not create the Python environment in the folder .venv.
    echo Put this folder in a simple place, for example C:\DesktopCalendar,
    echo then run this file again.
    echo.
    pause
    exit /b 1
)

REM ---------- 3. install the packages if they are missing ----------
"%VPY%" -c "import PyQt6" >nul 2>&1
if errorlevel 1 (
    echo Installing the packages... this needs internet and can take a minute.
    "%VPY%" -m pip install --upgrade pip
    "%VPY%" -m pip install -r "%~dp0requirements.txt"
    "%VPY%" -c "import PyQt6" >nul 2>&1
    if errorlevel 1 (
        echo.
        echo The packages did not install. Check the internet connection and
        echo run this file again.
        echo.
        pause
        exit /b 1
    )
)

REM ---------- 4. start the calendar ----------
if not exist "%VPYW%" set "VPYW=%VPY%"
start "" "%VPYW%" "%~dp0src\main.py"
if errorlevel 1 (
    echo.
    echo The calendar did not start.
    echo.
    pause
    exit /b 1
)
exit /b 0
