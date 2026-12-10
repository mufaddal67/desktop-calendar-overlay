"""App settings, persisted to a small JSON file."""
import json
import os

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".desktop_calendar.json")

DEFAULTS = {
    "position": "bottom-right",   # where the clock sits
    "opacity": 0.85,
    "show_clock": True,
    "show_on_desktop_only": True,
    "accent": "#7aa2f7",
    "google_calendar_id": "primary",
    "sync_interval_minutes": 15,
    "ics_path": None,
    "task_colors": ["#7aa2f7", "#9ece6a", "#e0af68", "#f7768e", "#bb9af7", "#7dcfff"],
}


def load():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH) as f:
                data = json.load(f)
            merged = dict(DEFAULTS)
            merged.update(data)
            return merged
        except Exception:
            pass
    return dict(DEFAULTS)


def save(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)
