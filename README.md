# Desktop Calendar Overlay

A lightweight, transparent calendar that lives on your desktop wallpaper.

It shows the whole month at once, with translucent coloured blocks for each
task/event on every day, plus a classy clock and date. It can sync with
Google Calendar (and any calendar that speaks iCal). You can edit tasks
right on the overlay. It only appears while you are looking at your
desktop, and it uses little CPU/RAM.

## Status

Work in progress. Built step by step.

## Run

```
pip install -r requirements.txt
python src/main.py
```

## Controls

- `Ctrl+Shift+E` toggle edit mode
- `Ctrl+Shift+H` hide/show overlay
- `Esc` cancel edit

## Project layout

```
src/
  main.py              entry point
  config.py            settings
  storage.py           local task store
  calendar_model.py    month grid + tasks
  ui/                  PyQt6 windows and widgets
  integrations/        Google Calendar + iCal sync
  win/                 Windows desktop (WorkerW) parenting
```

## Notes

- Windows only for now (desktop-wallpaper overlay uses the WorkerW trick).
- Google Calendar needs a `credentials.json` from Google Cloud Console.
