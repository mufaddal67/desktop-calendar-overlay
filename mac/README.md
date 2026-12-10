# macOS version (separate)

Run on macOS only:

```
pip install -r requirements-mac.txt
python mac/main.py
```

Notes:
- Desktop placement uses PyObjC to set the window level to the desktop. This was written but not tested on macOS (developed on Windows).
- Google Calendar sync works the same way (needs `credentials.json`).
