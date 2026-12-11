# Desktop Calendar Overlay

A lightweight, transparent calendar that lives on your desktop wallpaper.

It shows the whole month at once, with translucent coloured blocks for each
task/event on every day, plus a clock and date. It syncs with Google Calendar
and with any calendar that speaks iCal (Outlook, Apple, Google links). You can
add and edit tasks right on the overlay. It only repaints while you look at the
desktop, so it uses little CPU.

## Download and run (for friends testing it)

**Windows**

1. Go to https://github.com/mufaddal67/desktop-calendar-overlay
2. Press the green `Code` button, then `Download ZIP`.
3. Unzip the folder.
4. Double-click `run_windows.bat`. The first run installs the packages, then the
   calendar appears in the top-right corner. A calendar icon sits in the tray.

**macOS**

1. Download the ZIP the same way and unzip it.
2. Open Terminal in that folder and run `bash run_mac.command`. It installs
   the packages and starts the app.

The tray icon sits near the clock. Right-click it for the menu. Left-click it
to show or hide the calendar.

To remove it, quit from the tray menu and delete the folder. Settings live in
`~/.desktop_calendar.json`; tasks live in `~/.desktop_calendar_tasks.json`.

**If the first run stops with an error**

The launcher needs Python 3.9 or newer. If Python is missing it now says so
and does nothing else. Install it from
https://www.python.org/downloads/windows/ and tick `Add python.exe to PATH` on
the first installer screen, then double-click `run_windows.bat` again.

If the packages fail to install, check the internet connection and run the
file again. The launcher keeps a private `.venv` folder next to the code. If
that folder is damaged it is rebuilt on the next run; you can also delete it
by hand. Keep the unzipped folder in a simple path such as
`C:\DesktopCalendar` (no deep or odd folders).

## Settings

Right-click the tray icon and choose `Settings...`. The window has five tabs,
each with its own headings:

- **Clock**: show the clock, 24-hour or 12-hour time, drag the clock, reset its
  position, sync interval, duplicate removal.
- **Calendar**: layout, background strength, edge snap, fade in, clicking days
  on the wallpaper, staying on the desktop behind other apps, font, font scale,
  screen.
- **Colours**: gradient on/off, gradient start and end, accent colour, task
  palette. Click a colour for the spectrum. Right-click it to pick a colour
  from the screen with the dropper.
- **Calendars**: add, remove and enable calendars. Sync now.
- **Days**: pick a day and open it, or click any day on the calendar.

Press `Apply` to keep the window open, `Save` to close it, or `Cancel` to leave
the settings as they were.

## Layouts

- `corner`: compact widget in the top-right, draggable.
- `fullwall`: calendar covers the whole wallpaper, transparent.
- `tray`: hidden until you click the tray icon.

With `Stay on the desktop` on (the default), the calendar stays on the desktop
layer: other apps cover it, and it never floats in front of them. Turn it off in
`Settings... > Calendar` or in the tray menu if you want it always on top of the
desktop.

## Tasks on a day

Click a day on the calendar. A wide window opens for that day:

- Type a title, a time like `09:30`, pick a colour, press `Add`.
- Select a task, change the fields, press `Update selected`.
- Tick a task to mark it done.
- Press `Delete selected`, or `Close` / `Cancel` to leave.

## Many calendars and duplicates

Add any number of calendars in `Settings... > Calendars`. Each calendar has a
name, a type and a colour:

- **Google Calendar**: press `Sign in with Google...` and tick the calendars.
  You can also type a calendar ID by hand.
- **iCal / Outlook**: use an `.ics` link or a local `.ics` file.

All calendars show together. If the same event (same day, same time, same
title) comes from two calendars, the app keeps it once. A task you wrote
yourself always wins over a synced copy. If you remove a calendar, its events
are removed on the next sync. `Remove duplicates now` cleans the current store.

## Controls

- `<` / `>` arrows in the calendar header change month.
- Drag the clock to move it (when `clock_draggable` is true).
- Drag the window in corner layout; it snaps to screen edges.
- Click a day for the detail view.
- `Left` / `Right` arrows change month when the overlay has focus.
- `Esc` leaves edit mode / hides the tray overlay / closes.
- Tray -> `Move to next screen` moves the widget to another monitor.

## Sign in to Google Calendar

No calendar file to download. Open `Settings... > Calendars` and press
`Sign in with Google...`. The window walks you through it:

1. Press `Open the Google Cloud page`. Make a project, enable the Google
   Calendar API, then create an OAuth client of type `Desktop app`.
2. Download the JSON file and choose it in the window (or drop it on the
   window). The app keeps a copy at `~/.desktop_calendar_credentials.json`.
3. Press `Sign in with Google`. Your browser opens once; approve the access.
4. Tick the calendars you want and press `Add selected`. They sync every 15
   minutes from then on.

The sign-in is saved at `~/.desktop_calendar_token.json`, so you do it once.
`Sign out` in the same window removes it. Without a Google sign-in, iCal links
and files still work.

## Simulate the macOS run

`python tools/simulate_mac.py` fakes PyObjC, runs the macOS desktop code path,
draws the overlay at MacBook screen size and saves PNG images. It runs on
Windows too, so you can check the Mac look without a Mac. It is a simulation,
not a real Mac test.

## Project layout

```
src/
  main.py              entry point + tray menu
  config.py            settings
  storage.py           local task store, merge and duplicate removal
  calendar_model.py    month grid
  ui/overlay.py        overlay, day view, colour dropper
  ui/settings.py       settings window
  integrations/        Google Calendar and iCal sync
  win/                 Windows desktop (WorkerW) parenting
mac/
  main.py              macOS launcher
  desktop_parent.py    PyObjC desktop-level placement
tools/
  simulate_mac.py      macOS run simulation and screenshots
```

## Notes

- The wallpaper overlay uses the WorkerW trick on Windows and PyObjC window
  levels on macOS. The macOS path is written but not yet tested on Mac
  hardware; the simulation covers the code path only.
- Needs Python 3.9 or newer.
