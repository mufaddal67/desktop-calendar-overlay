@echo off
setlocal
cd /d "%~dp0"

echo Installing build dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install pyinstaller

echo Adding the Google sign-in key (from GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET)...
python scripts\write_google_key.py

echo Building .exe...
python -m PyInstaller --noconfirm --windowed --onefile --name "DesktopCalendar-Windows" --paths src --hidden-import version --collect-all certifi --collect-all tzdata --icon assets/icon.ico --add-data "assets;assets" src\main.py

echo.
echo Build complete. The exe is in dist\DesktopCalendar-Windows.exe
pause