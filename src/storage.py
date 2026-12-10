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


def _save_raw(data):
    with open(STORE_PATH, "w") as f:
        json.dump(data, f, indent=2)


def all_tasks():
    return _load_raw()


def tasks_for(date_str):
    return _load_raw().get(date_str, [])


def set_tasks(date_str, tasks):
    data = _load_raw()
    data[date_str] = tasks
    _save_raw(data)


def add_task(date_str, task):
    tasks = tasks_for(date_str)
    tasks.append(task)
    set_tasks(date_str, tasks)


def _task_key(task):
    return ((task.get("time") or "").strip(),
            (task.get("title") or "").strip().lower())


def _dedupe_list(tasks):
    """Drop same time + same title, and keep a manual task over a synced one."""
    seen = {}
    order = []
    for t in tasks:
        key = _task_key(t)
        if key[1] == "":
            order.append(t)          # keep empty titles, they are not duplicates
            continue
        current = seen.get(key)
        if current is None:
            seen[key] = t
            order.append(t)
            continue
        # duplicate: a manual task wins over a synced one
        if current.get("source") and not t.get("source"):
            seen[key] = t
            order[order.index(current)] = t
    return order


def dedupe_all():
    """Remove duplicate tasks in every day. Returns the count removed."""
    data = _load_raw()
    removed = 0
    changed = False
    for d in list(data.keys()):
        tasks = data.get(d) or []
        clean = _dedupe_list(tasks)
        removed += len(tasks) - len(clean)
        if len(clean) != len(tasks):
            changed = True
        data[d] = clean
    if changed:
        _save_raw(data)
    return removed


def merge_external(events_by_date, sources=None, dedupe=True):
    """Merge externally fetched events, replacing old ones from the same source.

    Only tasks whose ``source`` matches a source present in the incoming events
    (or in ``sources``) are removed; manual tasks and tasks from other sources
    are kept. With ``dedupe`` the same event seen in two calendars is kept once.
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
    if dedupe:
        for d in list(data.keys()):
            data[d] = _dedupe_list(data[d])
    _save_raw(data)


def prune_sources(active_sources):
    """Remove synced tasks whose calendar is no longer in the calendar list."""
    active = set(active_sources or ())
    data = _load_raw()
    changed = False
    for d in list(data.keys()):
        kept = [t for t in data[d]
                if not t.get("source") or t.get("source") in active]
        if len(kept) != len(data[d]):
            changed = True
        if kept:
            data[d] = kept
        else:
            del data[d]
    if changed:
        _save_raw(data)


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
