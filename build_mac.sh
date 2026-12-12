#!/bin/bash
# Build the Desktop Calendar macOS .app bundle.
# Run this on a Mac with Python 3 and the project cloned.
set -e

cd "$(dirname "$0")"

echo "Installing build dependencies..."
python3 -m pip install --upgrade pip
python3 -m pip install -r mac/requirements-mac.txt
python3 -m pip install pyinstaller

echo "Adding the Google sign-in key (from GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET)..."
python3 scripts/write_google_key.py

echo "Making macOS icon..."
sips -s format icns assets/icon.png --out assets/icon.icns

echo "Building .app bundle..."
python3 -m PyInstaller \
  --noconfirm \
  --windowed \
  --name "Desktop Calendar" \
  --paths src \
  --hidden-import version \
  --collect-all certifi --collect-all tzdata \
  --hidden-import macos.desktop --hidden-import objc --hidden-import AppKit --hidden-import Quartz --hidden-import Cocoa \
  --icon assets/icon.icns \
  --add-data "assets:assets" \
  mac/main.py

echo ""
echo "Build complete. The app is in dist/Desktop Calendar.app"
echo "To distribute, zip the .app and upload to GitHub Releases."