"""App settings, persisted to a small JSON file."""
import json
import os

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".desktop_calendar.json")

DEFAULTS = {
    "layout": "corner",          # corner | fullwall | tray
    "font_family": "Segoe UI",
    "font_scale": 1.0,
    "clock_draggable": True,
    "clock_pos": None,           # [x, y] or None
    "window_pos": None,          # [x, y] for corner layout
    "opacity": 0.72,             # background transparency (0..1)
    "show_clock": True,
    "clock_24h": True,           # False -> 12-hour clock
    "show_on_desktop_only": True,
    "accent": "#7aa2f7",
    "gradient_enabled": True,
    "gradient_start": "#232844",
    "gradient_end": "#10121c",
    "edge_snap": True,
    "screen_index": 0,
    "fade_in": True,
    "fullwall_clickable": False,  # let clicks reach the wallpaper overlay
    "desktop_only": True,         # keep the calendar on the desktop, behind apps
    "google_calendar_id": "primary",
    "sync_interval_minutes": 15,
    "dedupe_sync": True,          # remove duplicates from many calendars
    "calendars": [],             # [{name, type, value, color, enabled}]
    "task_colors": ["#7aa2f7", "#9ece6a", "#e0af68", "#f7768e", "#bb9af7", "#7dcfff"],
    "ics_path": None,
    "ics_url": None,
    "source_colors": {"google": "#7aa2f7", "ical": "#9ece6a", "outlook": "#0078d4"},
    "fonts": ["Segoe UI", "Calibri", "Consolas", "Georgia", "Tahoma"],
}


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
                     "value": data["ics_path"], "color": "#9ece6a",
                     "enabled": True})
    if data.get("ics_url"):
        url = data["ics_url"]
        is_outlook = "outlook" in url.lower()
        cals.append({"name": "Outlook" if is_outlook else "iCal feed",
                     "type": "ics", "value": url,
                     "color": "#0078d4" if is_outlook else "#9ece6a",
                     "enabled": True})
    if data.get("google_calendar_id"):
        cals.append({"name": "Google Calendar", "type": "google",
                     "value": data.get("google_calendar_id") or "primary",
                     "color": "#7aa2f7", "enabled": True})
    data["calendars"] = cals


def load():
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
            return merged
        except Exception:
            pass
    return dict(DEFAULTS)


def save(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)
