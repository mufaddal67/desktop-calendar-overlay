# Desktop Calendar Overlay

A lightweight, transparent calendar that lives on your desktop wallpaper.

It shows the whole month at once, with translucent coloured blocks for each
task/event on every day, plus a clock and date. It syncs with Google Calendar
and with any calendar that speaks iCal (Outlook, Apple, Google links). You can
add and edit tasks right on the overlay. It only repaints while you look at the
desktop, so it uses little CPU.

## Install on Windows

1. Download `DesktopCalendar-Setup.exe` from the
   [latest release](https://github.com/mufaddal67/desktop-calendar-overlay/releases/latest).
2. Run it. It installs for your account only, so no admin password is needed,
   into `%LOCALAPPDATA%\Programs\Desktop Calendar`.

You then have a proper Windows app:

- **Start menu and search**: type "Desktop Calendar" in Start.
- **Starts with Windows** (ticked by default in the installer; change it later
  under Settings > Placement > Open when I sign in). At sign-in it opens
  quietly: no update or "what is new" boxes, just the calendar. Updates show
  as a small tray notice instead.
- **Runs lightly in the background**: below-normal priority, no unpacking on
  every launch, and it hands its start-up memory back to Windows.
- **Uninstall** from Settings > Apps, like any other app. Your settings and
  tasks stay in your user folder.

Updates install themselves: click the tray notice, and the app closes, runs
the new installer silently and opens again.

A portable `DesktopCalendar-Windows.exe` (no install) is still attached to
each release.

Building the installer: the release workflow does it. By hand, build the
one-folder app with PyInstaller (`--onedir --name DesktopCalendar`), then run
`iscc installer\DesktopCalendar.iss` with Inno Setup 6.

## Run from source (for friends testing it)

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

The tray icon sits near the clock and shows today's date.

- **Right-click**: the menu. Layout, view, glass panel strength, font, clock,
  wallpaper colours, edit mode and sync all work straight from there, and the
  ticks always show what is in use.
- **Left-click**: show the calendar (in the tray layout it pops up above the
  tray and closes when you click away).
- **Double-click**: open Settings.
- **Middle-click**: turn edit mode on or off.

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

Right-click the tray icon and choose `Settings...`, or double-click the icon.
Pages sit in a sidebar on the left. On the right, a live preview shows the real
calendar on your own wallpaper, at the spot it sits on your screen, and
changes as you edit.

- **Appearance**: match colours to the wallpaper, the glass panel (on by
  default at 38%) and its strength, a custom panel tint, accent and text
  colours, task colours, font and size, and dark mode for the Settings window.
  The default font is Limelight, the same as the website; it ships with the
  app (`assets/fonts`, SIL Open Font License) and shows titles in capitals.
  Click a colour for the spectrum. Right-click it to pick a colour from the
  screen with the dropper.
- **Placement**: corner card, full wallpaper or tray only; month or week view;
  which screen; stay on the desktop behind other apps; keep the desktop icons
  in front of it (full wallpaper); edge snap; fade in; open at sign-in; put it
  back in the corner.
- **Clock**: show the clock, 24-hour or 12-hour time, drag the clock, reset its
  position.
- **Calendars**: add, remove and enable calendars, sync now, sync interval,
  duplicate removal.
- **Days**: pick a day and open it, or click any day on the calendar.

### Colours that stand out against your wallpaper

The app reads the wallpaper pixels behind the calendar and picks colours that
oppose them:

- text is light on a dark wallpaper and dark on a light one;
- the accent, used for today, the date line and the outline around every day,
  is the wallpaper's opposite hue, bright on a dark wallpaper and deep on a
  light one;
- the glass panel takes a deep or pale tint of the wallpaper, so the text
  lifts off it without hiding the desktop.

It looks again every few minutes, so a new wallpaper is picked up by itself.
Picking an accent or text colour yourself turns the matching option off.

Press `Apply` to keep the window open, `Save` to close it, or `Cancel` to leave
the settings as they were (it asks first when something is unsaved).

## Week view and search

The tray menu has `View`: pick `Week` for seven days, each with room for its
tasks, or `Month` for the whole month. Click the round arrows (or use the arrow
keys) to move; `Today` (or the T key) jumps back. Click any day to open it.

In the day window a search box sits above the task list. Type a few letters to
show only the tasks that match. The place of each task is kept, so ticking,
editing and deleting still touch the right one.

The calendar sits on a sheet of tinted glass (38% by default), so it is easy
to see from the first launch while the wallpaper still shows through. Change
the strength, or turn it off, from `Glass panel` in the tray menu or in
**Appearance**.

## Layouts

- `corner`: compact widget in the top-right, draggable.
- `fullwall`: calendar covers the whole wallpaper.
- `tray`: hidden until you click the tray icon.

With `Stay on the desktop` on (the default), the calendar stays on the desktop
layer: other apps cover it, and it never floats in front of them. Turn it off in
`Settings... > Placement` or in the tray menu if you want it always on top of the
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

- **Google Calendar**: press `Sign in with Google...`, approve in the browser
  and tick the calendars. You can also type a calendar ID by hand.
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

## Add Google Calendar with its link (recommended)

Settings > Calendars > **Add Google Calendar**. The button opens Google
Calendar's settings. Click the calendar under *Settings for my calendars*,
scroll to *Integrate calendar*, copy the **Secret address in iCal format**
(`https://calendar.google.com/calendar/ical/.../basic.ics`) and paste it in.
No sign-in and no "unverified app" screen. Repeat for each calendar. Keep the
address private: anyone with it can read that calendar.

## Sign in to Google Calendar (advanced)

No calendar file to download and no setting up. Open `Settings... > Calendars`
and press `Sign in with Google...`:

1. Your browser opens. Choose your Google account.
2. Press `Allow`. The window says that the app reads your events and cannot
   change them.
3. Come back to the app. It adds all your calendars by itself. They sync
   every 5 minutes from now on. To add or remove a calendar later, open the
   same window again.

The sign-in is saved at `~/.desktop_calendar_token.json`, so you do it once.
`Sign out` in the same window removes it. Without a Google sign-in, iCal links
and files still work.

If the browser says `Google hasn't verified this app`, press `Advanced`, then
`Go to Desktop Calendar (unsafe)`. This warning is normal for a small app that
friends test.

## For the owner: put the Google key in the app

The one press sign-in works when the app carries its own Google key. Without
that key, the app shows the longer key-file steps instead.

1. Open https://console.cloud.google.com/apis/credentials and make a project.
2. Enable `Google Calendar API` in `APIs and services > Library`.
3. In `OAuth consent screen`, choose `External`. Add your own email as a test
   user. Fill the app name and your email. Add the scope
   `.../auth/calendar.readonly`.
4. In `Credentials`, press `Create credentials > OAuth client ID`, type
   `Desktop app`, then copy the client ID and the client secret.
5. Do not paste the key into the source: the repository is public. In GitHub,
   open `Settings > Secrets and variables > Actions` and add two repository
   secrets, `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. The release
   workflow writes them into the build (`scripts/write_google_key.py`), and a
   tagged release fails if they are missing.
6. For a local run or build, set them in the shell first:

   ```bash
   GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... python scripts/write_google_key.py
   ```

   That writes `src/integrations/_google_key.py`, which git ignores.

Two things to know:

- Google says the secret of a desktop app cannot stay fully secret, because it
  ships inside the app. It is still kept out of the public source, so nobody
  can copy it straight into their own app. Never use this client for a web
  server.
- While the consent screen is in `Testing`, only the test users you added can
  sign in, and the sign-in dies after 7 days. Press `Publish app` to move to
  `In production`. Then any Google user can sign in, up to 100 users, and the
  sign-in stays. The 100 user cap and the warning screen go away only after
  Google verifies the app.

## Outlook sign-in

Settings > Calendars > **Sign in with Outlook** connects an Outlook.com,
Hotmail or Microsoft 365 account through Microsoft Graph. Every calendar on
the account is added; repeating meetings, local times and Teams join links
come through. The token is kept in `~/.desktop_calendar_ms_token.json`.

### For the owner: get the Microsoft app ID (once, free)

1. Go to https://entra.microsoft.com and sign in with any Microsoft account.
2. **App registrations** > **New registration**.
   - Name: `Desktop Calendar`
   - Supported account types: **Accounts in any organizational directory and
     personal Microsoft accounts**
   - Redirect URI: platform **Public client/native (mobile & desktop)**,
     value `http://localhost`
3. Press **Register** and copy the **Application (client) ID**.
4. Under **API permissions**, check that `User.Read` is there and add
   **Microsoft Graph > Delegated > Calendars.Read**. No secret is needed.
5. Put the ID in `CLIENT_ID` in `src/integrations/outlook.py` so every copy of
   the app can sign in. Official builds already have one, so people just
   press the button. A fork can use its own ID there, or set
   `CAL_MS_CLIENT_ID`.


1. Change the version in `src/version.py`, for example to `1.1.0`.
2. Commit and push the change.
3. Push a tag with the same number:

   ```bash
   git tag v1.1.0
   git push origin v1.1.0
   ```

GitHub Actions builds both apps and publishes the release by itself. You upload
nothing by hand. The release holds three files:

- `DesktopCalendar-Windows.exe` - the app, ready to run.
- `DesktopCalendar-Windows.zip` - the same exe in a zip, if a browser blocks exe files.
- `DesktopCalendar-macOS.zip` - the Mac app bundle.

Watch the run under `Actions` on GitHub. The built files also appear there as
artifacts, if you want to test one before the release is ready.

To build on your own computer instead: `build_windows.bat` on Windows,
`build_mac.sh` on a Mac.

## Simulate the macOS run

`python tools/simulate_mac.py` fakes PyObjC, runs the macOS desktop code path,
draws the overlay at MacBook screen size and saves PNG images. It runs on
Windows too, so you can check the Mac look without a Mac. It is a simulation,
not a real Mac test.

## Project layout

```
src/
  main.py              entry point
  ui/tray.py           tray icon, its menu and mouse actions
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
