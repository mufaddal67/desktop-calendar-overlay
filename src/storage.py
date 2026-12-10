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


def merge_external(events_by_date, sources=None):
    """Merge externally fetched events, replacing previous ones from the same source only.

    Only tasks whose ``source`` matches a source present in the incoming events
    (or in ``sources``) are removed; manual tasks and tasks from other sources
    are kept.
    """
    data = _load_raw()
    if sources is None:
        sources = set()
        for evs in (events_by_date or {}).values():
            for e in (evs or []):
                if isinstance(e, dict) and e.get("source"):
                    sources.add(e.get("source"))
    sources = set(sources or ())
    # remove old external entries only for the sources being updated
    for d in list(data.keys()):
        data[d] = [t for t in data[d]
                   if not (t.get("source") and t.get("source") in sources)]
        if not data[d]:
            del data[d]
    for d, evs in (events_by_date or {}).items():
        data.setdefault(d, [])
        data[d].extend(evs or [])
    with open(STORE_PATH, "w") as f:
        json.dump(data, f, indent=2)


def update_task(date_str, index, **changes):
    """Change fields of one task in place (title, time, color, done)."""
    tasks = tasks_for(date_str)
    if 0 <= index < len(tasks):
        tasks[index].update(changes)
        set_tasks(date_str, tasks)
        return True
    return False


def delete_task(date_str, index):
    tasks = tasks_for(date_str)
    if 0 <= index < len(tasks):
        del tasks[index]
        set_tasks(date_str, tasks)
