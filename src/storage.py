"""Local task store: date -> list of {title, color, time, done}."""
import json
import os

STORE_PATH = os.path.join(os.path.expanduser("~"), ".desktop_calendar_tasks.json")


def _load_raw():
    if os.path.exists(STORE_PATH):
        try:
            with open(STORE_PATH) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def all_tasks():
    return _load_raw()


def tasks_for(date_str):
    return _load_raw().get(date_str, [])


def set_tasks(date_str, tasks):
    data = _load_raw()
    data[date_str] = tasks
    with open(STORE_PATH, "w") as f:
        json.dump(data, f, indent=2)


def add_task(date_str, task):
    tasks = tasks_for(date_str)
    tasks.append(task)
    set_tasks(date_str, tasks)


def merge_external(events_by_date):
    """Merge externally fetched events, replacing previous ones with same source."""
    data = _load_raw()
    # remove old external entries
    for d in list(data.keys()):
        data[d] = [t for t in data[d] if not t.get("source")]
        if not data[d]:
            del data[d]
    for d, evs in events_by_date.items():
        data.setdefault(d, [])
        data[d].extend(evs)
    with open(STORE_PATH, "w") as f:
        json.dump(data, f, indent=2)


def delete_task(date_str, index):
    tasks = tasks_for(date_str)
    if 0 <= index < len(tasks):
        del tasks[index]
        set_tasks(date_str, tasks)
