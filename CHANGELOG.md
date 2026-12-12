# Changes

Every release gets a short list of what changed. The build workflow copies the
section that matches the tag into the release page on GitHub.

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
