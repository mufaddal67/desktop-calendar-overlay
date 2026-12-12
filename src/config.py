"""App settings, persisted to a small JSON file."""
import json
import os

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".desktop_calendar.json")
BACKUP_PATH = CONFIG_PATH + ".bak"

# Bump this when the default look changes, so old configs pick it up once.
LOOK_VERSION = 2

DEFAULTS = {
    "layout": "corner",          # corner | fullwall | tray
    "view": "month",             # month | week
    "start_with_windows": True,   # add the app to the Windows sign-in list
    "last_run_version": "",       # used to show the notes once after an update
    "font_family": "Segoe UI",
    "font_scale": 1.0,
    "clock_draggable": True,
    "clock_pos": None,           # [x, y] or None
    "window_pos": None,          # [x, y] for corner layout
    "opacity": 0.0,              # paper panel strength (0 = fully transparent)
    "show_clock": True,
    "clock_24h": True,           # False -> 12-hour clock
    "show_on_desktop_only": True,
    "accent": "#c1442e",
    "text_color": "#1c1a17",     # clock, dates and task text
    "auto_text": True,            # follow the wallpaper, until the user picks
    "gradient_enabled": False,   # no panel until the user asks for one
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
    "task_colors": ["#c1442e", "#b07d2b", "#3f5d4b", "#2f4858",
                    "#8a5a44", "#7a6a58"],
    "ics_path": None,
    "ics_url": None,
    "source_colors": {"google": "#c1442e", "ical": "#3f5d4b", "outlook": "#2f4858"},
    "fonts": ["Segoe UI", "Georgia", "Calibri", "Tahoma", "Consolas"],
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
    """Move an old dark config to the transparent paper look, once."""
    if int(data.get("look_version", 0) or 0) >= LOOK_VERSION:
        return
    # Keep a custom accent if the user picked one; only replace the old default.
    old_accent = str(data.get("accent", "")).lower()
    for key in LOOK_KEYS:
        if key == "accent" and old_accent not in ("", "#7aa2f7"):
            continue
        data[key] = DEFAULTS[key]
    data["look_version"] = LOOK_VERSION


def load():
    if not os.path.exists(CONFIG_PATH) and os.path.exists(BACKUP_PATH):
        try:
            import shutil
            shutil.copy2(BACKUP_PATH, CONFIG_PATH)
        except Exception:
            pass
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH) as f:
                data = json.load(f)
            merged = dict(DEFAULTS)
            merged.update(data)
            # merge nested dicts
            merged["source_colors"] = {**DEFAULTS["source_colors"],
                                       **merged.get("source_colors", {})}
            _migrate_calendars(merged)
            _migrate_look(merged)
            return merged
        except Exception:
            pass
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
    with open(CONFIG_PATH, "w") as f:
        json.dump(data, f, indent=2)
