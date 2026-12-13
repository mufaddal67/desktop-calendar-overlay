"""Local task store: date -> list of {title, color, time, done}."""
import functools
import json
import os
import threading

STORE_PATH = os.path.join(os.path.expanduser("~"), ".desktop_calendar_tasks.json")

# Calendar sync runs on a background thread while the user may be adding or
# ticking off tasks, so every read-modify-write holds this lock.
_LOCK = threading.RLock()


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        with _LOCK:
            return fn(*a, **kw)
    return wrapper


def _load_raw():
    if os.path.exists(STORE_PATH):
        # Older versions wrote the file in the system encoding.
        for enc in ("utf-8", None):
            try:
                with open(STORE_PATH, encoding=enc) as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
            except Exception:
                continue
    return {}


def _save_raw(data):
    # Write to a temp file first so a crash or a reader never sees half a file
    # (a half file used to read as empty and the next save wiped every task).
    tmp = STORE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, STORE_PATH)
    try:
        from config import private_file
        private_file(STORE_PATH)
    except Exception:
        pass


@_locked
def all_tasks():
    return _load_raw()


@_locked
def tasks_for(date_str):
    return _load_raw().get(date_str, [])


@_locked
def set_tasks(date_str, tasks):
    data = _load_raw()
    data[date_str] = tasks
    _save_raw(data)


@_locked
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
        winner, loser = current, t
        if current.get("source") and not t.get("source"):
            winner, loser = t, current
        # ticked off in either copy stays ticked off
        if loser.get("done") and not winner.get("done"):
            winner = dict(winner, done=True)
        if winner is not current:
            seen[key] = winner
            pos = next(i for i, x in enumerate(order) if x is current)
            order[pos] = winner
    return order


@_locked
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


@_locked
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
    # Remember which synced events the user ticked off, so a re-sync (which
    # replaces every event of the source) does not un-tick them.
    done_keys = set()
    for d, tasks in data.items():
        for t in tasks or []:
            if t.get("done") and t.get("source") in sources:
                done_keys.add((d, _task_key(t)))
    # remove old external entries only for the sources being updated
    for d in list(data.keys()):
        data[d] = [t for t in data[d]
                   if not (t.get("source") and t.get("source") in sources)]
        if not data[d]:
            del data[d]
    for d, evs in (events_by_date or {}).items():
        data.setdefault(d, [])
        for e in evs or []:
            if done_keys and isinstance(e, dict) and (d, _task_key(e)) in done_keys:
                e = dict(e, done=True)
            data[d].append(e)
    if dedupe:
        for d in list(data.keys()):
            data[d] = _dedupe_list(data[d])
    _save_raw(data)


@_locked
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


def _find(tasks, index, expect):
    """The index of the task to change, or None.

    ``expect`` is the task as the caller last saw it. A calendar sync can
    reorder or replace the day's list while a window is open, so when the task
    at ``index`` is no longer that one, look for it by time and title.
    """
    if expect is None:
        return index if 0 <= index < len(tasks) else None
    key = _task_key(expect)
    if 0 <= index < len(tasks) and _task_key(tasks[index]) == key:
        return index
    for i, t in enumerate(tasks):
        if _task_key(t) == key:
            return i
    return None


@_locked
def update_task(date_str, index, expect=None, **changes):
    """Change fields of one task in place (title, time, color, done)."""
    tasks = tasks_for(date_str)
    index = _find(tasks, index, expect)
    if index is not None:
        tasks[index].update(changes)
        set_tasks(date_str, tasks)
        return True
    return False


@_locked
def delete_task(date_str, index, expect=None):
    tasks = tasks_for(date_str)
    index = _find(tasks, index, expect)
    if index is not None:
        del tasks[index]
        set_tasks(date_str, tasks)
