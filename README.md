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

## Layouts

Switch via tray menu:
- `corner`: compact widget in the top-right, draggable.
- `fullwall`: calendar covers the whole wallpaper, transparent.
- `tray`: hidden until you click the tray icon, then opens enlarged.

## Fonts

Switch via tray menu. Scale in `~/.desktop_calendar.json` (`font_scale`).

## Controls

- Drag the clock to move it (when `clock_draggable` is true).
- Drag the window background in corner layout to move it.
- Click a day for a wide detail view of that day's tasks with times.
- `Left` / `Right` arrows change month (when focused).
- `Esc` exits edit mode / hides (tray layout) / closes.

## Google Calendar setup

1. Create a project in Google Cloud Console.
2. Enable the Google Calendar API.
3. Create OAuth 2.0 Desktop credentials and download as `credentials.json`.
4. Put `credentials.json` in the folder you run the app from.
5. On first sync a browser window opens for login; token is saved to `~/.desktop_calendar_token.json`.

## iCal

Set `"ics_path"` in `~/.desktop_calendar.json` to a local `.ics` file to import it.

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
