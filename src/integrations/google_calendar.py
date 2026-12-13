"""Google Calendar sync. Uses the sign-in from google_auth."""
import os
import datetime

from integrations import google_auth

SCOPES = google_auth.SCOPES
TOKEN_PATH = google_auth.TOKEN_PATH
CREDS_PATH = google_auth.CREDS_PATH

PAST_DAYS = 365 * 2
FUTURE_DAYS = 365 * 3

GOOGLE_COLORS = {
    "1": "#7986cb", "2": "#33b679", "3": "#8e24aa", "4": "#e67c73",
    "5": "#f6bf26", "6": "#f4511e", "7": "#039be5", "8": "#616161",
    "9": "#3f51b5", "10": "#0b8043", "11": "#d50000",
}


def is_available():
    """True when this computer is signed in to Google."""
    # A saved sign-in carries its own client id, so it keeps working even in
    # a build without the app's key (a local test build). The key is only
    # needed to sign in anew.
    return google_auth.is_signed_in()


def list_calendars():
    return google_auth.list_calendars()


def fetch_events(days=None, calendar_id=None, source="google", default_color=None):
    """Return dict date_str -> list of {title, color, time, done, source}.

    All events are fetched, including ones years in the past and future.
    """
    creds = google_auth.load_credentials()
    if creds is None:
        return {}
    try:
        from googleapiclient.discovery import build
    except Exception:
        return {}

    service = build("calendar", "v3", credentials=creds, cache_discovery=False)
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    # Two years back, three ahead. The old 20 years each way made a daily
    # repeating event come back as ~15,000 copies on every sync: slow, and
    # heavy on battery and data for nothing anyone scrolls to.
    time_min = (now - datetime.timedelta(days=PAST_DAYS)).isoformat() + "Z"
    time_max = (now + datetime.timedelta(days=FUTURE_DAYS)).isoformat() + "Z"

    if calendar_id is None:
        from config import load as load_config
        calendar_id = load_config().get("google_calendar_id", "primary")
    events = []
    page_token = None
    while True:
        kwargs = dict(calendarId=calendar_id or "primary", timeMin=time_min,
                      timeMax=time_max, maxResults=2500, singleEvents=True,
                      orderBy="startTime")
        if page_token:
            kwargs["pageToken"] = page_token
        events_result = service.events().list(**kwargs).execute()
        events.extend(events_result.get("items", []))
        page_token = events_result.get("nextPageToken")
        if not page_token:
            break

    out = {}
    if default_color is None:
        from config import load as load_config
        default_color = load_config().get("source_colors", {}).get("google", "#7aa2f7")
    for e in events:
        if e.get("status") == "cancelled":
            continue
        # A meeting you said No to is not on your day (Fantastical and
        # Google's own app hide it too).
        if any(a.get("self") and a.get("responseStatus") == "declined"
               for a in e.get("attendees") or []):
            continue
        start = e.get("start", {}).get("dateTime") or e.get("start", {}).get("date")
        if not start:
            continue
        date_str = start[:10]
        title = e.get("summary", "(no title)")
        time_str = ""
        if "T" in start:
            # Google gives the time in the calendar's own time zone. Show it
            # in this computer's time zone, like every other calendar app
            # (a 9:00 New York meeting is 14:00 in London, maybe a day apart).
            ls = _local(start)
            if ls is not None:
                date_str, time_str = ls.date().isoformat(), ls.strftime("%H:%M")
            else:
                time_str = start[11:16]
        cid = e.get("colorId")
        color = GOOGLE_COLORS.get(cid, default_color) if cid else default_color
        task = {"title": title, "color": color,
                "time": time_str, "done": False, "source": source}
        end = e.get("end", {}).get("dateTime") or ""
        if "T" in end:
            le = _local(end)
            task["end"] = le.strftime("%H:%M") if le is not None else end[11:16]
        link = e.get("hangoutLink") or ""
        if not link:
            from integrations.ics_events import meeting_link
            entry = (e.get("conferenceData") or {}).get("entryPoints") or []
            link = next((p.get("uri", "") for p in entry
                         if p.get("entryPointType") == "video"), "") or meeting_link(
                e.get("location"), e.get("description"))
        if link:
            task["link"] = link
        if "T" not in start:
            # All-day: "end" is the day after the last day. Show every day of
            # a short multi-day event (a 3-day trip), like the other calendars.
            try:
                d0 = datetime.date.fromisoformat(start[:10])
                d1 = datetime.date.fromisoformat(
                    (e.get("end", {}).get("date") or start)[:10])
                days = max(1, (d1 - d0).days)
            except ValueError:
                out.setdefault(date_str, []).append(task)
                continue
            if days > 14:
                days = 1
            for n in range(days):
                out.setdefault((d0 + datetime.timedelta(days=n)).isoformat(),
                               []).append(dict(task))
            continue
        out.setdefault(date_str, []).append(task)
    return out


def _local(value):
    """An RFC 3339 time from Google ("2026-03-08T09:00:00-05:00") as a naive
    datetime in this computer's local time, or None if it cannot be read."""
    try:
        dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt
    return dt.astimezone().replace(tzinfo=None)
