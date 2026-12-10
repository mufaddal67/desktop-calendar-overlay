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

macOS: `pip install -r mac/requirements-mac.txt` then `python mac/main.py`.
Both platforms share the same UI code.

## Layouts

Switch via tray menu:
- `corner`: compact widget in the top-right, draggable.
- `fullwall`: calendar covers the whole wallpaper, transparent.
- `tray`: hidden until you click the tray icon, then opens enlarged.

## Look and colours

- Tray -> `Overlay colour` -> `Gradient start…` / `Gradient end…` / `Accent…`
  opens a colour spectrum picker.
- The same menu has `Pick … from screen`, a dropper that freezes the screen
  and takes the colour under your click.
- `Show gradient background` toggles the translucent gradient.
- `opacity` in `~/.desktop_calendar.json` sets how strong the background is.
- Tray -> `12-hour clock` switches between 24-hour and 12-hour time.

## Fonts

Switch via tray menu. Scale in `~/.desktop_calendar.json` (`font_scale`).

## Controls

- `<` / `>` arrows in the calendar header change month.
- Drag the clock to move it (when `clock_draggable` is true).
- Drag the window background in corner layout to move it; it snaps to screen edges.
- Click a day for a wide detail view of that day's tasks with times.
- In the detail view, tick a task to mark it done, or select it and use
  `Update selected` to edit it in place.
- `Left` / `Right` arrows change month (when focused).
- `Esc` exits edit mode / hides (tray layout) / closes.
- Tray -> `Move to next screen` moves the widget to another monitor.

## Google Calendar setup

1. Create a project in Google Cloud Console.
2. Enable the Google Calendar API.
3. Create OAuth 2.0 Desktop credentials and download as `credentials.json`.
4. Put `credentials.json` in the folder you run the app from.
5. On first sync a browser window opens for login; token is saved to `~/.desktop_calendar_token.json`.

## iCal

Set `"ics_path"` in `~/.desktop_calendar.json` to a local `.ics` file to import it.
Set `"ics_url"` for a remote feed (Outlook, Google, Apple).
Synced events replace only events from the same source; your manual tasks
and other calendars are kept.

## Project layout

```
src/
  main.py              entry point
  config.py            settings
  storage.py           local task store
  calendar_model.py    month grid + tasks
  ui/                  PyQt6 windows and widgets (shared by both OSes)
  integrations/        Google Calendar + iCal sync
  win/                 Windows desktop (WorkerW) parenting
mac/
  main.py              macOS launcher
  desktop_parent.py    PyObjC desktop-level placement
```

## Notes

- The desktop-wallpaper overlay uses the WorkerW trick on Windows and
  PyObjC window levels on macOS.
- Google Calendar needs a `credentials.json` from Google Cloud Console.
