"""Turn iCalendar (.ics) text into the app's {date: [task]} shape.

Used by the .ics/URL calendars (Outlook, iCloud links, Google exports) and by
the Apple iCloud sign-in. It handles what the old line-by-line reader missed:

- repeating events (weekly meetings and so on) show on every day they happen,
- times in UTC or another time zone are shown in this computer's local time,
- long titles folded over several lines and escaped commas read correctly,
- a meeting link (Teams, Zoom, Meet, Webex) is kept so it can be joined.

If the icalendar libraries are missing, a simple reader is used instead.
"""
import datetime
import re

# Expand repeating events over this window around today.
PAST_DAYS = 60
FUTURE_DAYS = 366
# An all-day event longer than this is shown on its first day only.
MAX_SPAN_DAYS = 14

_LINK_RE = re.compile(
    r"https://[^\s<>\"'\\]*(?:teams\.microsoft\.com|teams\.live\.com|zoom\.us|"
    r"meet\.google\.com|webex\.com|whereby\.com|gotomeeting\.com|"
    r"chime\.aws)[^\s<>\"'\\]*", re.I)


def meeting_link(*texts):
    """The first online-meeting link found in any of the texts, or ""."""
    for t in texts:
        if not t:
            continue
        m = _LINK_RE.search(str(t))
        if m:
            return m.group(0).rstrip(").,;>")
    return ""


def _local(dt):
    """A timezone-aware datetime in local time; naive ones stay as they are."""
    if isinstance(dt, datetime.datetime) and dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


def _task(title, time_str, color, source, link="", end=""):
    t = {"title": title or "(event)", "color": color, "time": time_str,
         "done": False, "source": source}
    if end:
        t["end"] = end
    if link:
        t["link"] = link
    return t


def events_from_text(text, source="ical", default_color="#9ece6a", today=None):
    """Return {date_str: [task]} for every event in the .ics text."""
    if not text:
        return {}
    try:
        return _with_library(text, source, default_color, today)
    except ImportError:
        return _simple(text, source, default_color)
    except Exception:
        # A feed the library cannot read: still show what can be read.
        return _simple(text, source, default_color)


def _with_library(text, source, default_color, today):
    import icalendar
    import recurring_ical_events

    today = today or datetime.date.today()
    start = today - datetime.timedelta(days=PAST_DAYS)
    end = today + datetime.timedelta(days=FUTURE_DAYS)
    out = {}
    cals = icalendar.Calendar.from_ical(text, multiple=True)
    for cal in cals:
        for ev in recurring_ical_events.of(cal).between(start, end):
            if str(ev.get("STATUS", "")).upper() == "CANCELLED":
                continue
            dts = ev.get("DTSTART")
            if dts is None:
                continue
            s = _local(dts.dt)
            dte = ev.get("DTEND")
            e = _local(dte.dt) if dte is not None else None
            title = str(ev.get("SUMMARY", "") or "").strip()
            color = str(ev.get("COLOR", "") or "").strip() or default_color
            link = meeting_link(ev.get("URL"), ev.get("LOCATION"),
                                ev.get("X-MICROSOFT-SKYPETEAMSMEETINGURL"),
                                ev.get("DESCRIPTION"))
            if isinstance(s, datetime.datetime):
                end_str = e.strftime("%H:%M") if isinstance(e, datetime.datetime) else ""
                out.setdefault(s.date().isoformat(), []).append(
                    _task(title, s.strftime("%H:%M"), color, source, link, end_str))
                continue
            # All-day: DTEND is the day after the last day.
            days = 1
            if isinstance(e, datetime.date) and not isinstance(e, datetime.datetime):
                days = max(1, (e - s).days)
            if days > MAX_SPAN_DAYS:
                days = 1
            for n in range(days):
                d = s + datetime.timedelta(days=n)
                out.setdefault(d.isoformat(), []).append(
                    _task(title, "", color, source, link))
    for tasks in out.values():
        tasks.sort(key=lambda t: (t["time"] == "", t["time"]))
    return out


def _unfold(text):
    """Join folded lines: a line starting with a space continues the last."""
    return re.sub(r"\r?\n[ \t]", "", text)


def _unescape(value):
    return (value.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",")
            .replace("\\;", ";").replace("\\\\", "\\")).strip()


def _simple(text, source, default_color):
    """Fallback reader: one entry per event, no repeats, UTC made local."""
    text = _unfold(text)
    out = {}
    for block in text.split("BEGIN:VEVENT"):
        if "END:VEVENT" not in block:
            continue
        if re.search(r"^STATUS:\s*CANCELLED", block, re.M | re.I):
            continue
        m = re.search(r"^SUMMARY[^:\n]*:(.*)$", block, re.M)
        summary = _unescape(m.group(1)) if m else ""
        m = re.search(r"^DTSTART[^:\n]*:(\d{8})(?:T(\d{6})(Z?))?", block, re.M)
        if not m:
            continue
        day, hms, utc = m.group(1), m.group(2), m.group(3)
        m = re.search(r"^COLOR:(.*)$", block, re.M)
        color = (m.group(1).strip() if m else "") or default_color
        d = datetime.date(int(day[0:4]), int(day[4:6]), int(day[6:8]))
        time_str = ""
        if hms:
            dt = datetime.datetime(d.year, d.month, d.day,
                                   int(hms[0:2]), int(hms[2:4]))
            if utc:
                dt = _local(dt.replace(tzinfo=datetime.timezone.utc))
            d, time_str = dt.date(), dt.strftime("%H:%M")
        out.setdefault(d.isoformat(), []).append(
            _task(summary, time_str, color, source, meeting_link(block)))
    return out
