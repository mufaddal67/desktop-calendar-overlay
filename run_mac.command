#!/bin/bash
# Start the Desktop Calendar overlay on macOS. Double-click this file.
cd "$(dirname "$0")" || exit 1

if [ ! -x ".venv/bin/python" ]; then
    echo "First run: installing the packages..."
    python3 -m venv .venv || exit 1
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r mac/requirements-mac.txt || exit 1
fi

.venv/bin/python mac/main.py
