# macOS version

Run on macOS:

```
chmod +x run_mac.command
./run_mac.command
```

Or by hand:

```
pip install -r mac/requirements-mac.txt
python mac/main.py
```

Settings: right-click the tray icon, then `Settings...`.

Notes:
- Desktop placement (src/macos/desktop.py) uses PyObjC to put the window just
  above the desktop icons and behind every app, on every Space. It is not
  tested on Mac hardware yet. `python tools/simulate_mac.py` runs
  the same code path with a fake PyObjC layer on any computer.
- Google Calendar sync works the same way (needs `credentials.json`).
- If macOS blocks the app, allow Python in System Settings > Privacy & Security.
