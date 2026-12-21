"""App settings, persisted to a small JSON file."""
import json
import os

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".desktop_calendar.json")
BACKUP_PATH = CONFIG_PATH + ".bak"

# Bump this when the default look changes, so old configs pick it up once.
LOOK_VERSION = 4

DEFAULTS = {
    "layout": "corner",          # corner | fullwall | tray
    "view": "month",             # month | week
    "week_start": "monday",      # monday | sunday
    "start_with_windows": True,   # add the app to the Windows sign-in list
    "last_run_version": "",       # used to show the notes once after an update
    "font_family": "Limelight",  # same display font as the website (bundled)
    "font_scale": 1.0,
    "clock_draggable": True,
    "title_draggable": True,      # month title can be dragged in edit mode
    "weather_draggable": True,    # weather card can be dragged
    "clock_scale": 1.0,
    "weather_scale": 1.0,
    "title_scale": 1.0,
    "weather_pos": None,         # [x, y] for the weather card
    "bold_days": True,            # all calendar text bold; day names and numbers solid
    "small_text_boost": 1.2,      # day names, numbers and events a bit larger
    "clock_pos": None,           # [x, y] or None
    "window_pos": None,          # [x, y] for corner layout
    "opacity": 0.38,             # glass panel strength (0 = fully transparent)
    "calendar_opacity": 1.0,     # the whole calendar: 1 = solid, 0.2 = faint
        "show_clock": True,
    "clock_24h": True,         # False -> 12-hour clock
    "show_weather": True,      # weather for the day, auto-enabled on install
    "weather_style": "minimal",  # minimal | soft | outline
    "weather_lat": None,
    "weather_lon": None,
    "background_image": None,  # path to a custom background image
    "show_next_up": True,         # "Next · in 12 min" line under the calendar
    "remind_minutes": 5,          # tray reminder before timed events (0 = off)
    "headsup_minutes": 30,        # earlier, quieter heads-up (0 = off)
    "evening_nudge": True,        # evening note about tomorrow's plans
    "evening_time": "20:00",
    "last_evening_nudge": "",     # date the evening note was last shown
    "show_on_desktop_only": True,
    "accent": "#5b8cff",
    "text_color": "#14161b",     # clock, dates and task text
    "auto_text": True,            # follow the wallpaper, until the user picks
    "vibrant_text": True,         # with auto_text: bold yellow / burgundy text
    "auto_accent": True,          # accent and day outlines oppose the wallpaper
    "gradient_enabled": True,    # glass panel behind the calendar
    "auto_panel": True,           # panel tint follows the wallpaper
    "gradient_start": "#f3efe6",
    "gradient_end": "#e3dccb",
    "edge_snap": True,
    "screen_index": 0,
    "fade_in": True,
    "desktop_only": True,         # keep the calendar on the desktop, behind apps
    "keep_icons_on_top": False,   # full wallpaper: leave the desktop icons in front
    "google_calendar_id": "primary",
    "sync_interval_minutes": 5,
    "dedupe_sync": True,          # remove duplicates from many calendars
    "calendars": [],             # [{name, type, value, color, enabled}]
    "task_colors": ["#5b8cff", "#ff6b6b", "#ffb547", "#3ecf8e",
                    "#b07cff", "#2ec5d3"],
    "ics_path": None,
    "ics_url": None,
    "source_colors": {"google": "#5b8cff", "ical": "#3ecf8e", "outlook": "#2ec5d3"},
    "fonts": ["Limelight", "System", "Segoe UI", "Inter", "Helvetica Neue",
              "Georgia", "Calibri", "Consolas"],
}

# The old look. Only these keys are reset once, so nothing else is lost.
LOOK_KEYS = ("opacity", "gradient_enabled", "gradient_start", "gradient_end",
             "accent", "text_color", "task_colors", "source_colors")


def calendar_source(cal):
    """Stable id used to tell which calendar an event came from."""
    if cal.get("source"):
        return str(cal["source"])
    return f"{cal.get('type', 'ics')}:{cal.get('value', '')}"


def _migrate_calendars(data):
    """Build the calendar list from the old single-calendar settings."""
    if data and "calendars" in data:
        return
    cals = []
    if data.get("ics_path"):
        cals.append({"name": "Local .ics file", "type": "ics",
                     "value": data["ics_path"], "color": "#3f5d4b",
                     "enabled": True})
    if data.get("ics_url"):
        url = data["ics_url"]
        is_outlook = "outlook" in url.lower()
        cals.append({"name": "Outlook" if is_outlook else "iCal feed",
                     "type": "ics", "value": url,
                     "color": "#2f4858" if is_outlook else "#3f5d4b",
                     "enabled": True})
    if data.get("google_calendar_id"):
        cals.append({"name": "Google Calendar", "type": "google",
                     "value": data.get("google_calendar_id") or "primary",
                     "color": "#c1442e", "enabled": True})
    data["calendars"] = cals


def _migrate_look(data):
    """Move an old config to the current look, once."""
    version = int(data.get("look_version", 0) or 0)
    if version >= LOOK_VERSION:
        return
    if version in (2, 3):
        if version == 2:
            _migrate_to_glass(data)
        _migrate_to_limelight(data)
        data["look_version"] = LOOK_VERSION
        return
    # Keep a custom accent if the user picked one; only replace the old default.
    old_accent = str(data.get("accent", "")).lower()
    for key in LOOK_KEYS:
        if key == "accent" and old_accent not in ("", "#7aa2f7"):
            continue
        data[key] = DEFAULTS[key]
    _migrate_to_glass(data)
    _migrate_to_limelight(data)
    data["look_version"] = LOOK_VERSION


def _merge_fonts(data):
    fonts = list(data.get("fonts") or [])
    data["fonts"] = list(DEFAULTS["fonts"]) + [f for f in fonts
                                              if f not in DEFAULTS["fonts"]]


def _migrate_to_limelight(data):
    """1.4: the website's Limelight font, unless the user picked another."""
    if data.get("font_family") in (None, "", "Segoe UI", "System"):
        data["font_family"] = "Limelight"
    _merge_fonts(data)


def _migrate_to_glass(data):
    """1.4: glass panel on, a little stronger, colours from the wallpaper.

    Only the old defaults change; a panel the user tuned keeps its strength.
    """
    try:
        strength = float(data.get("opacity", 0.0) or 0.0)
    except (TypeError, ValueError):
        strength = 0.0
    if not data.get("gradient_enabled") or strength <= 0.2:
        data["opacity"] = DEFAULTS["opacity"]
    data["gradient_enabled"] = True
    data["auto_panel"] = True
    data["auto_accent"] = True
    _merge_fonts(data)


def load():
    if not os.path.exists(CONFIG_PATH) and os.path.exists(BACKUP_PATH):
        try:
            import shutil
            shutil.copy2(BACKUP_PATH, CONFIG_PATH)
        except Exception:
            pass
    for path in (CONFIG_PATH, BACKUP_PATH):
        if not os.path.exists(path):
            continue
        # A broken settings file (power cut mid-save) falls back to the
        # backup instead of starting over with no calendars.
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                continue
            merged = dict(DEFAULTS)
            merged.update(data)
            # merge nested dicts
            merged["source_colors"] = {**DEFAULTS["source_colors"],
                                       **merged.get("source_colors", {})}
            _migrate_calendars(merged)
            _migrate_look(merged)
            return merged
        except Exception:
            continue
    fresh = dict(DEFAULTS)
    fresh["look_version"] = LOOK_VERSION
    return fresh


def save(cfg):
    cfg.setdefault("look_version", LOOK_VERSION)
    # Keys that start with "_" are live values, found again each start.
    data = {k: v for k, v in cfg.items() if not str(k).startswith("_")}
    # Keep a backup so settings survive a bad update or a broken file.
    try:
        if os.path.exists(CONFIG_PATH):
            import shutil
            shutil.copy2(CONFIG_PATH, BACKUP_PATH)
    except Exception:
        pass
    # Write a temp file, then swap it in: a crash never leaves half a file.
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    private_file(tmp)
    try:
        os.replace(tmp, CONFIG_PATH)
    except OSError:
        # Windows: another program (antivirus, a sync tool) can hold the file
        # for a moment. Write it in place instead of losing the change.
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        try:
            os.remove(tmp)
        except OSError:
            pass
    private_file(CONFIG_PATH)
    private_file(BACKUP_PATH)


def private_file(path):
    """Only this user may read the file (it can hold sign-in details).

    macOS / Linux: mode 600. Windows: the home folder is already private to
    the user, so nothing to do.
    """
    if os.name == "nt":
        return
    try:
        if os.path.exists(path):
            os.chmod(path, 0o600)
    except OSError:
        pass
