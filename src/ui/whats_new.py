"""Short notes that the app shows once after it updates."""

NOTES = {
    "1.6.16": [
        "Fixed: the app closed when the mouse moved over the calendar in "
        "edit mode, and its buttons did nothing in view-only.",
        "New bold weather icons in four styles (Settings > Clock), with a "
        "moon on clear nights.",
        "Weather retries by itself when there is no connection.",
        "Close and resize handles show only in edit mode, beside the text.",
    ],
    "1.6.6": [
        "Show calendar brings the calendar in front; one Esc sends it back "
        "behind your apps. A small hint says so.",
        "Uses far less CPU while it sits on the desktop.",
        "Days pop up under the cursor only in edit mode.",
        "Removed a small bar before the day name that looked like a letter.",
    ],
    "1.6.5": [
        "With edit mode off, clicks go straight through the calendar to your "
        "desktop and apps. Its buttons (Sync now, Join, Today, arrows) still "
        "work.",
        "New Sync now button, bottom left.",
        "Colour presets in Settings > Appearance: one click for a whole look.",
        "Bold, larger text that stands out on any wallpaper.",
        "Drag the clock and the month title smoothly in edit mode; they snap "
        "to the corners and the centre.",
        "Show calendar brings the calendar in front of your apps.",
    ],
    "1.6.4": [
        "Fixed: on Windows 10 the full-wallpaper calendar could be invisible "
        "when edit mode was off.",
    ],
    "1.6.3": [
        "Fixed: the calendar vanished when you turned edit mode off.",
        "Days pop up a little when you point at them again, in view-only "
        "mode too.",
    ],
    "1.6.2": [
        "Fixed: the app could close straight away on start without showing "
        "anything.",
        "Meetings you declined in Google or Outlook are hidden.",
        "After sleep, at midnight or when you change time zone, the calendar "
        "catches up on its own.",
        "Steadier syncing: being offline no longer looks like being signed "
        "out, and failed syncs retry by themselves.",
    ],
    "1.6.1": [
        "New opacity slider (Settings > Appearance, or the tray menu): make "
        "the whole calendar more see-through so your wallpaper shows.",
        "A fresher Settings window: switches instead of tick boxes, icons in "
        "the sidebar, and each section in its own card.",
        "Calendars page: Google, iCloud, Outlook and other calendars each get "
        "a tile with a Connected badge, and the list shows names, not secret "
        "links.",
        "Quick accent colours next to the colour picker.",
        "Ctrl+S (Cmd+S on a Mac) saves Settings.",
        "macOS: the built-in dynamic wallpapers are read properly, so the "
        "calendar's colours match them.",
    ],
    "1.6.0": [
        "Sign in with Outlook, Hotmail or Microsoft 365 in Settings > "
        "Calendars: no setup needed any more.",
        "Gentle reminders: a quiet heads-up 30 minutes before, a reminder "
        "just before, and one evening note about tomorrow (Settings > Clock).",
        "Online meetings get a Join Now button on the calendar 10 minutes "
        "before they start, and keep it until they end.",
        "In the evening, once today is done, the calendar shows tomorrow's "
        "first event.",
        "iCloud (Apple) calendars sign in and sync properly now.",
        "Events in two calendars (for example Outlook and a shared link) no "
        "longer disappear when you turn one of them off.",
        "Your tasks are saved more safely while a sync runs.",
    ],
    "1.5.1": [
        "Edit mode no longer puts the calendar over your apps.",
        "macOS: the calendar stays on the desktop, and it can open at sign-in.",
        "Switching between Full wallpaper and Corner no longer makes the "
        "calendar disappear.",
        "Changing the screen resolution or scaling no longer leaves the "
        "calendar out of place.",
        "The calendar stays on the desktop and never covers your apps.",
        "Updates no longer fail with a certificate error on some PCs.",
        "Full wallpaper no longer covers the taskbar.",
        "Week view no longer hangs off the edge of the screen.",
        "The clock can't be dragged off screen any more.",
    ],
    "1.5.0": [
        "Add Google Calendar by pasting its secret link: no sign-in and no "
        "warning screen.",
        "Sign in with Outlook or Microsoft 365 in Settings > Calendars.",
        "A 'Next' line shows what is coming up today, with a Join button "
        "for online meetings.",
        "Reminders a few minutes before each event (Settings > Clock).",
        "Weeks can start on Sunday (Settings > Placement).",
        "Repeating events from Outlook and iCloud links now show on every "
        "day, at the right local time.",
        "The Settings preview now matches the desktop calendar exactly.",
    ],
    "1.4.0": [
        "A new, cleaner look: a glass panel, rounded days, and Limelight, "
        "the same font as the website.",
        "Colours now stand out against your wallpaper: today, the date line "
        "and the outline of every day use the wallpaper's opposite colour.",
        "The calendar starts a little more solid (38% glass) so it is easy "
        "to see.",
        "The Settings preview is now the real calendar on your own wallpaper.",
        "The tray menu works again: layout, view, glass, font and clock "
        "change at once. Double-click the icon for Settings, middle-click "
        "for edit mode.",
        "A Today button next to the month arrows.",
        "A proper Windows installer: Start menu, search, starts with "
        "Windows, uninstall from Settings > Apps.",
    ],
    "1.3.7": [
        "The updater now removes the old version before installing.",
    ],
    "1.3.6": [
        "Fixed the Start menu entry showing a Python icon.",
    ],
    "1.3.5": [
        "Fixed the update check (SSL certificate error).",
    ],
    "1.3.4": [
        "Calendar now syncs events from all years, not just recent ones.",
        "The calendar now starts with a light 20% panel so it is visible.",
    ],
    "1.3.3": [
        "Google sign-in and Settings windows can now be minimised.",
    ],
    "1.3.2": [
        "The app now has a proper icon on Windows and macOS.",
    ],
    "1.3.1": [
        "The app now opens on sign-in by default.",
        "It is registered in the Start menu so you can open it when closed.",
    ],
    "1.3.0": [
        "Apple iCloud sign-in added (app-specific password).",
        "Settings backup added; faster sync (5 min); dark mode toggle.",
    ],
    "1.2.9": [
        "Apple iCloud calendars can now be added via a public link.",
    ],
    "1.2.8": [
        "Settings preview now sits at the top and looks like the website preview.",
    ],
    "1.2.7": [
        "Colour options live in Settings now, not the tray menu.",
        "Settings has a live preview that updates as you change options.",
    ],
    "1.2.6": [
        "macOS no longer asks for screen recording at start.",
        "The chosen layout is ticked in the tray menu and stays until you "
        "change it.",
        "Full wall on macOS stays on your main screen.",
        "The clock keeps its place for each layout and view.",
        "On first launch the accent colour is picked to oppose the wallpaper.",
    ],
    "1.2.5": [
        "The app now shows up in the Windows Start menu and macOS Spotlight "
        "search, even when it is not running.",
    ],
    "1.2.4": [
        "Edit mode now really takes clicks: in full wall with icons on top, "
        "turning edit mode on puts the calendar above the icons so you can "
        "open days. The tray menu shows whether edit mode is on or off.",
    ],
    "1.2.3": [
        "Toggle edit mode from the tray: off makes the calendar see-through "
        "and lets clicks reach the icons behind it.",
    ],
    "1.2.2": [
        "The icon tick box now puts the calendar on the wallpaper, so your "
        "desktop icons stay in front of it.",
    ],
    "1.2.1": [
        "A new tick box in Settings, Placement: keep the desktop icons in "
        "front of the calendar in full wall.",
    ],
    "1.2.0": [
        "Full wall is a normal window again: you can click days and drag the "
        "clock in it.",
        "A week view: seven days, with room for each task.",
        "A search box in the day window, for busy days.",
        "An option to start the app when you sign in to Windows.",
        "Every label in Settings starts with a capital letter.",
    ],
}


def notes_for(version):
    """The lines that belong to this version, or an empty list."""
    return NOTES.get(str(version).strip(), [])


def _key(version):
    out = []
    for part in str(version).strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out)


def notes_since(last, current):
    """Every note newer than `last`, up to `current`, newest first.

    Someone who skips a release still hears about what it brought.
    """
    lo, hi = _key(last), _key(current)
    lines = []
    for version in sorted(NOTES, key=_key, reverse=True):
        if lo < _key(version) <= hi:
            lines.extend(NOTES[version])
    return lines or notes_for(current)
