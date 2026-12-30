# Changes

Every release gets a short list of what changed. The build workflow copies the
section that matches the tag into the release page on GitHub.

## 1.6.16

- Fixed the app closing by itself: since the close (X) buttons came in 1.6.12,
  any mouse move or click on the calendar in edit mode hit an error that shut
  the app down. With edit mode off, the same error stopped Sync now, Today
  and the month arrows from working.
- An unexpected error is now written to the log and the calendar keeps
  running, instead of the whole app closing.
- New weather icons: bold, solid shapes that read at a small size. Four
  styles (Solid, Two-tone, Colour, Bold outline); Solid is the default. Clear
  nights show a moon.
- Weather retries after a minute when there is no connection, updates after
  sleep, loads at once when switched on, and works behind antivirus or
  company networks that check secure traffic.
- The close and resize handles show only in edit mode, where they work, and
  sit beside the text instead of on top of it.
- The clock no longer disappears while you drag the weather, a resized clock
  can be grabbed anywhere, and resizing starts without a jump.
- The clock keeps a margin from the right edge in its default place.
- Moving, resizing or closing something on the calendar while Settings is
  open is no longer undone when you press Save.
- Settings: Refresh location and weather works and says how it went, a new
  background image shows in the preview at once, and "Put back" also resets
  the weather and the sizes. The tray menu has a Show weather switch.

## 1.6.6

- Fixed the calendar staying in front of other apps (after Show calendar,
  and at times in general): a check added to save CPU failed quietly and
  stopped the calendar from going back behind apps. After Esc the app you
  were in gets the keyboard back.
- One Esc press now always sends the calendar back after Show calendar.
  Windows often kept the keyboard on the app you were in, so Esc never
  reached the calendar and it stayed in front. The calendar now really takes
  the focus, Esc works even if it doesn't, and clicking another app ends it
  reliably. macOS brings the app forward so Esc reaches it there too.
- Show calendar shows a small hint at the bottom: press Esc, or click
  anywhere else, to send the calendar back.
- Removed the small accent bar before the day name under the clock; it
  read like a stray letter "I".
- Days pop up under the cursor only in edit mode, not while you are just
  looking at the calendar.
- Lighter when idle: in view-only the calendar no longer checks the cursor 25
  times a second. It checks a few times a second, and quickly only when the
  cursor is near one of its buttons; in edit mode it does not check at all.
  On Windows it also no longer re-stacks itself every two seconds when it is
  already in the right place.

## 1.6.5

- Bold text: everything on the calendar (clock, month title, day names,
  day numbers, events, the sync line) is drawn bold, and day names and
  numbers are fully solid, so they stand out instead of looking
  see-through. The weekday names are a little larger. Settings > Appearance > Text has a switch.
- Larger text: the month title is a few points bigger, and day names, day
  numbers, events and the sync line are about 20% larger, so they read on
  smaller monitors. Settings > Appearance > Text > Small text sets it
  (Normal, Larger, Largest).
- The month title can be dragged in edit mode, smoothly, and snaps to the
  corners and the centre like the clock. "Put the clock and month title
  back" in Settings returns both to their places.
- View-only really lets clicks through now: with edit mode off, clicks go
  to the desktop and the apps behind the calendar, in Full wallpaper and
  Corner layouts. Since 1.6.4 the calendar is a normal window on Windows 10,
  and Qt's click-through flag never reached the system, so it caught
  clicks. The calendar's own buttons (Join, Sync now, Today and the month
  arrows) still take clicks when the cursor is on them. The corner widget is
  also a little see-through in view-only, like the full wallpaper. macOS too.
- New Sync now button next to the sync status, bottom left.
- A Google sign-in keeps syncing even in a build without the app's key.
- Bold text by default: when the text follows the wallpaper, it is now a
  strong yellow on dark wallpapers and a deep burgundy on light ones, instead
  of white or black that can vanish into the picture. If the accent is
  already close to that colour, hot pink or deep teal is used instead.
  Settings > Appearance > Wallpaper matching has a switch to go back to
  plain white and black. A text colour you picked yourself is left alone.
- Fixed: running the app from source (as developers do) deleted the
  installed app's Start menu shortcut. Only shortcuts that start Python are
  cleaned up now.
- The sync status now says why it failed where it can: "sign in again in
  Settings" when every failing calendar needs a sign-in, or "no internet".
- Smoother clock dragging: the calendar is no longer redrawn and your
  settings are no longer written to disk on every mouse move. Only the clock
  moves, about three times faster per frame, and its spot is saved when you
  let go.
- The clock snaps to the four corners and the exact centre when dragged near
  them. A dashed outline shows the nearest spot, and turns solid when it
  snaps; the centre also shows centre lines.
- Colour presets: Settings > Appearance has eight ready-made colour sets
  (Sand, Midnight, Aurora, Sunset, Rose, Ocean, Lavender, Graphite), each
  drawn as a tiny calendar. One click sets the glass panel, accent and text
  colours together, chosen so the text stays readable. The preset in use is
  outlined, and every colour can still be changed one by one afterwards.
- "Show calendar" (tray menu, or a click on the tray icon) now brings the
  Full wallpaper and Corner calendar in front of your apps. It goes back
  behind them as soon as you click another app or the desktop, or press Esc.
  Before, it only made the calendar visible on the desktop, so it seemed to
  do nothing. Windows and macOS.
- Fixed: a minimized calendar could never come back. Show desktop / Win+D,
  or a tool that hides windows, could minimize the desktop calendar, and as
  it has no taskbar button it stayed gone. It now un-minimizes itself right
  away in the Full wallpaper and Corner layouts, and Show calendar restores it.

## 1.6.4

- Fixed: on Windows 10 (and Windows 11 before 24H2) the Full wallpaper
  calendar was invisible in view-only mode with "Keep icons on top". It was
  placed inside Explorer's wallpaper window, where Qt cannot draw a
  see-through window (UpdateLayeredWindowIndirect fails). There it now stays
  a normal window at the very bottom: see-through, and clicks still reach
  the desktop icons. Windows 11 24H2 and newer keep the under-the-icons
  layout. macOS is not affected.
- Safer releases: every build now starts the real app on Windows and macOS
  and walks the layouts that broke before (full wall with icons on top, edit
  mode on and off, corner). A crash, a hidden calendar or a failed draw
  stops the release.
- PyQt6 is pinned to the tested 6.12 series, so a new version can no longer
  slip into a build unnoticed (that is what broke 1.6.0).
- The app keeps a small log at ~/.desktop_calendar.log with crash stacks and
  Qt warnings, so a silent failure leaves a trace.

## 1.6.3

- Fixed: turning edit mode off in Full wallpaper with "Keep icons on top"
  made the calendar vanish. Moving the window back onto the wallpaper layer
  sends it no paint message, so Qt treated it as hidden and stopped drawing.
  The window is now told to redraw whenever it joins or leaves that layer.
- Days pop up a little under the mouse again: the box grows and lifts
  slightly, then eases back when the mouse leaves. It works in every layout
  and in view-only full wall too, where the calendar lets clicks through to
  the desktop icons and so never saw the mouse. Windows and macOS.

## 1.6.2

- Fixed: the app closed straight away on start, with nothing on screen,
  when built with PyQt6 6.12 or newer (as 1.6.0 and 1.6.1 were). The calendar's Windows
  message hook handed Qt back an empty value, which crashed it the moment the
  window appeared. Affects Windows and macOS builds alike.
- Meetings you declined (Google and Outlook) are hidden.
- After sleep or a clock jump the calendar re-syncs once Wi-Fi is back,
  redraws and goes back onto the desktop. At midnight the month and week
  views move to the new day, and time zone changes apply without a restart.
- One sync at a time; network failures retry after 1, 3 and 10 minutes.
  Being offline no longer looks like being signed out, and an expired or
  revoked Google or Outlook sign-in shows "Sign in" again.
- Google: times follow the computer's time zone, and multi-day all-day
  events show on every day.
- Settings are saved safely (a broken file falls back to the backup) and
  settings, task and token files are private on macOS.
- Windows 11 24H2 and newer: "Keep icons on top" uses the new desktop layout.
- The Google sign-in key is no longer in the public source code.

## 1.6.1

- New opacity slider for the whole calendar, from solid down to 20%, at the
  top of Settings > Appearance with the live preview following it, and a
  "Calendar opacity" menu in the tray (menu bar on macOS) with quick steps.
  Full wallpaper in view-only mode stays a little lighter on top of that so
  the desktop icons show. Uses Qt window opacity, which works on Windows and
  macOS alike.
- Settings redesign. Switches replace tick boxes, the sidebar has icons, the
  app logo and links to What's new and the website, and every section sits in
  its own card with the title inside. Number boxes are sized to their values.
- Calendars page: four tiles (Google, Apple iCloud, Outlook, any other .ics)
  with a Connected badge, a "Your calendars" card with an empty state, and the
  list shows each calendar's name and kind instead of its secret address
  (hover to see it).
- Quick accent colours next to the colour picker.
- Ctrl+S (Cmd+S on macOS) saves Settings.
- After an update that skipped a version, the "What's new" notice lists the
  changes of every version in between.
- macOS: the built-in .heic dynamic wallpapers are read through AppKit when
  Qt cannot open them, so wallpaper-matched colours work there too. Settings
  says "menu bar" instead of "tray", hides the Windows-only "icons in front"
  option, and shows a macOS file path example.
- Running from source now finds the app icon.

## 1.6.0

- Outlook sign-in works for everyone: the app now has its own Microsoft
  app ID, so Outlook, Hotmail and Microsoft 365 accounts (work, school and
  personal) can sign in with one click, on Windows and macOS.
- Gentle reminders, all as small tray notices, never a window:
  - An early heads-up before timed events (30 minutes by default, set it
    or turn it off in Settings > Clock > Coming up).
  - The reminder just before (5 minutes by default) now covers every
    event, not only the next one; events at the same time share one notice.
  - An evening note about tomorrow (8 pm by default): the first event and
    how many more. It shows once per evening.
- Join Now: online meetings (Teams, Zoom, Meet, Webex) get a Join Now
  button on the calendar 10 minutes before they start, and it stays until
  the meeting ends. Before that the Next line stays quiet.
- In the evening, once today has nothing left, the Next line shows
  tomorrow's first event in a softer colour.
- Times in the Next line and reminders follow the 12/24-hour clock setting.
- iCloud (Apple) calendars: sign-in and sync were rewritten. iCloud's
  replies were not being read (it formats them differently from what the
  old code expected), so Apple sign-in found no calendars. The app now
  follows iCloud's redirects to your own calendar server, leaves out
  Reminders lists, uses each calendar's own colour, accepts app-specific
  passwords pasted with spaces, gives clearer errors, and signs in without
  freezing Settings.
- Several calendars together: events that are in two calendars (for
  example Outlook and a shared link) no longer vanish for a while when one
  of them is turned off. Outlook sync waits and retries when Microsoft
  says it is busy.
- Sync fixes found in testing:
  - Ticking off a synced event (Google, Outlook, Apple, links) now stays
    ticked after the next sync, also when the event is in two calendars.
  - Outlook all-day events made in another time zone (common in the Gulf,
    Asia and the Americas) no longer show a day early.
  - Zoom, Teams or Meet links written in an Outlook event's text now get
    the Join Now button too.
  - Ticking, editing or deleting in a day's list while a sync runs no longer
    changes the wrong task.
  - Cancelled events stay hidden even when a feed can only be read simply.
- Tasks are saved safely: a sync and a task you add at the same moment no
  longer overwrite each other, a save is never half written, and titles
  with emoji save on every PC.

## 1.5.1

- Edit mode no longer brings the calendar in front of your apps: it stays
  behind them, so you can only edit it where you can actually see it.
- macOS fixes: the calendar now really sits on the desktop (just above the
  icons, behind every app, on every Space, out of Cmd+Tab); the desktop code
  was written before but never called, so the calendar was a normal window
  that could cover apps or vanish when another app was in front. "Open when
  I sign in" now works on macOS (a LaunchAgent). The single-copy check uses
  a real file lock, so a stale lock can no longer stop the app opening.
- Switching between Full wallpaper and Corner no longer leaves the calendar
  invisible. The app used to send the window to the very bottom of the
  window stack, which after the wallpaper layer was used is *under* the
  wallpaper. It now goes just above the desktop, always detaches from the
  wallpaper layer when leaving Full wallpaper, and checks a moment after
  every layout change that the calendar is really visible.
- Follows display changes: when the resolution, scaling, taskbar size or
  monitors change, full wallpaper resizes to the new screen and the corner
  widget keeps its place relative to the screen (top-right stays top-right)
  while staying fully visible. Wallpaper colours are read again.
- The calendar never comes in front of other apps any more. On Windows every
  attempt to raise it (clicking it, Win+D, Alt+Tab, an app closing, a click
  on the tray icon) is turned into "stay at the bottom", so it only shows on
  the desktop. The tray click no longer brings it to the front for 20
  seconds. Edit mode and the Tray-only layout still come forward on purpose.
- Fixed updates failing with "CERTIFICATE_VERIFY_FAILED: unable to get
  issuer certificate" on some PCs (often antivirus or a company network that
  checks HTTPS). The app now verifies downloads the way Windows and macOS do
  (truststore), for updates and calendar sync alike, and shows a real
  progress bar. If a download is still blocked, it offers to open the
  download page in the browser. Copies older than 1.5.1 need one manual
  install of DesktopCalendar-Setup.exe from the website to get this fix.
- Full wallpaper no longer covers the taskbar: it fills the screen's work
  area, so the taskbar (and the macOS dock) stays visible and usable.
- Switching the corner widget to the wider week view, or moving it to
  another screen, slides it back so the whole calendar stays on screen.
- The clock can no longer be dragged off screen: every edge stays inside the
  calendar, and an old off-screen position is pulled back in.

## 1.5.0

- Add Google Calendar without signing in: Settings > Calendars > "Add Google
  Calendar" opens Google Calendar's settings, shows three short steps and
  takes the calendar's secret iCal address. No "unverified app" screen.
  Signing in with Google is still there as the advanced option.
- Outlook sign-in: Settings > Calendars > Sign in with Outlook connects an
  Outlook.com, Hotmail or Microsoft 365 account (Microsoft Graph, browser
  sign-in, read-only). Every calendar on the account syncs, with repeats,
  local times and Teams join links.
- "Next" line: the bottom of the calendar shows what comes next today
  ("NEXT · IN 12 MIN Design review"), with a JOIN button when the event has a
  Teams, Zoom, Meet or Webex link. The tray tooltip shows it too.
- Reminders: a small tray notice a few minutes before each timed event
  (5 minutes by default, set in Settings > Clock, or Off). Click it to join.
- Week start: choose Sunday or Monday in Settings > Placement.
- Outlook, iCloud and other .ics calendars: repeating events now show on
  every day they happen (before, only the first one did), times in UTC or
  another time zone are shown in your local time, long titles and commas
  read correctly, and webcal:// links work. Same for the Apple iCloud
  sign-in.
- The day window shows end times and a Join meeting button for online
  meetings.
- Settings preview now matches the desktop calendar exactly: it uses the
  same wallpaper colour reading, the live clock, the sync status, and where
  you last dragged the widget and the clock.

## 1.4.0

- New look: a glass panel behind the calendar, rounded day tiles, a round
  today badge and pill-shaped tasks.
- Limelight, the website's title font, is now the app's default font and
  ships with the app (assets/fonts, SIL Open Font License). With Limelight
  the month, weekday and date line are shown in capitals; small task text
  stays in a clean sans so it is easy to read. Settings titles use it too.
- Colours that oppose the wallpaper: the app reads the wallpaper behind the
  calendar and uses its opposite hue for today, the date line and the outline
  of every day; text is light on dark wallpapers and dark on light ones; the
  panel takes a tint of the wallpaper. It looks again every few minutes.
- The glass panel is on by default at 38%, so the calendar is easy to see on
  first launch (the old 20% default never showed, because the panel was off).
- Settings: new sidebar layout, light and dark themes, and a live preview that
  draws the real calendar on your own wallpaper at its place on the screen.
- Tray menu fixed: picking a layout passed the wrong value and broke the
  calendar; every option now applies at once, saves, and keeps an open
  Settings window in step. Ticks are read fresh each time the menu opens.
- Tray icon: double-click opens Settings, middle-click toggles edit mode, and
  the icon's date changes at midnight. Settings opens once instead of stacking
  windows.
- Tray layout pops up above the tray and closes when you click away, without
  changing your layout setting.
- Windows installer (`DesktopCalendar-Setup.exe`): installs per user with no
  admin prompt, adds a Start menu entry that Windows Search finds, an entry
  in Settings > Apps with an uninstaller, start at sign-in (on by default) and
  an optional desktop shortcut. Updates run the installer silently.
- Quieter in the background: started at sign-in it opens with no boxes;
  update and "what is new" notices are tray notifications; below-normal
  priority; one-folder build so nothing is unpacked on each launch; start-up
  memory handed back to Windows; desktop checks every 2 s and none while
  hidden.
- Start menu fix: the clean-up of old shortcuts could delete the app's own
  shortcut; it now keeps any shortcut to the running app, and PowerShell no
  longer flashes a window. A start-up entry that points at a missing file is
  repaired.
- A Today button (and the T key) jumps back to the current month or week.
- Faster drawing: tasks are read once per redraw instead of once per day cell,
  and the calendar redraws once a minute instead of every second.
- Fixes: "Reset clock position" works again; Apply re-enables after a change;
  Settings no longer loses unsaved edits when it is minimised and restored;
  the "What is new" box no longer comes back after a tray change; the day
  window's colour picker shows colour chips; months with five weeks no longer
  leave an empty row.

## 1.3.10

- Fixed the Start Menu opening a terminal instead of the app.

## 1.3.7

- The updater now removes the old version before installing the new one.

## 1.3.6

- Fixed the Start menu entry showing a Python icon.

## 1.3.5

- Fixed the update check SSL certificate error.

## 1.3.4

- Calendar sync now includes events from all years.
- The calendar starts with a 20% panel so it is visible on first launch.

## 1.3.3

- Google sign-in and Settings windows can now be minimised.

## 1.3.2

- Added a proper app icon for Windows and macOS.

## 1.3.1

- The app opens on sign-in by default.
- The app is registered in the Start menu.

## 1.3.0

- Apple iCloud sign-in with an app-specific password.
- Settings backup file; sync defaults to every 5 minutes.
- Dark mode toggle in Settings.

## 1.2.9

- Apple iCloud calendars can be added with a public link.

## 1.2.8

- Settings preview moved to the top and restyled to match the website.

## 1.2.7

- Colour options are now only in Settings, not the tray menu, on Windows and
  macOS.
- Settings shows a live preview of the calendar that updates as you change
  options.

## 1.2.6

- macOS no longer asks for screen recording permission at start-up. The app
  reads the wallpaper file instead of grabbing the screen.
- The layout you pick is ticked in the tray menu and stays until you pick
  another one.
- Full wall on macOS stays on the main screen instead of making a new
  full-screen Space.
- The clock keeps its own place for each layout and for month and week view,
  so it no longer disappears when you switch.
- On the first launch the app reads the wallpaper and picks an accent colour
  that opposes it, so text stays legible.

## 1.2.5

- The app now adds itself to the Windows Start menu (and to ~/Applications on
  macOS), so typing its name finds it even when it is not running.

## 1.2.4

- Edit mode now really takes clicks in full wall with the desktop icons in
  front. Turning edit mode on lifts the calendar above the icons so you can
  open days; turning it off drops it back under the icons and makes it
  see-through. The tray menu shows whether edit mode is on or off.

## 1.2.3

- Toggle edit mode from the tray now also changes the look: when it is off
  (view only) the calendar becomes a little see-through and lets clicks reach
  the desktop icons behind it. When it is on, the calendar takes clicks and
  shows at full strength.

## 1.2.2

- The icon tick box now works the only way Windows allows. A normal window
  cannot go under the desktop icons, because Windows pins its own desktop
  windows at the very bottom. The calendar moves into the wallpaper layer
  instead: it draws on the wallpaper, and your icons stay in front of it.
- If a click on a day does nothing in that mode, Windows is sending the click
  to the icon layer first. Untick the box and the calendar takes clicks again.

## 1.2.1

- A new tick box in Settings, Placement: `Keep The Desktop Icons In Front Of
  It`. In full wall the desktop icons sit in front of the calendar, so they
  stay visible and clickable. The calendar still takes a click on its days, and
  it still covers the wallpaper. Off by default.
- The start-up entry was tested: ticking the box writes the entry, and unticking
  it removes the entry.

## 1.2.0

- Full wall works again. It was a window inside a Windows wallpaper layer, and
  on some Windows builds it sat behind the wallpaper: you saw nothing and could
  not click a day. It is a normal full-screen window now, so clicks and drags
  work there.
- A week view, from the tray menu or Settings: seven days, each with room for
  its tasks.
- A search box in the day window. Ticking, editing and deleting still touch the
  right task while a search is on.
- An option to start the app when you sign in to Windows.
- A short "What is new" box after an update.
- Every label, tick box and button in Settings starts with a capital letter.

## 1.1.4

- The settings cards have room above the title, so a title no longer sits on the
  card border.

## 1.1.3

- The corner widget could stay inside a Windows wallpaper layer. There it took
  no clicks and no drags. It now leaves that layer on every layout change.
- Task colours get brighter on a dark wallpaper, like the accent. The hue you
  picked stays the same.
- Settings uses a column of bubbles on the left, one scrollable page at a time,
  and a link back to the main page.

## 1.1.2

- The accent gets brighter when the text switches to light, so the date line and
  today's outline stay clear on a dark wallpaper.

## 1.1.1

- The text colour is read from the wallpaper: light text on a dark one, dark text
  on a light one. A colour you pick yourself takes over.
- Leaving the full wallpaper layout to the corner layout no longer hides the
  calendar.
- The corner widget no longer floats above other windows at start-up.

## 1.1.0

- New paper-and-ink look that matches the website.
- Google sign-in cards, a cleaner tray menu and a clear day window.
- Releases are built and published by GitHub Actions when a `v*` tag is pushed.
