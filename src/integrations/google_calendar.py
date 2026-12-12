"""Google Calendar sync. Uses the sign-in from google_auth."""
import os
import datetime

from integrations import google_auth

SCOPES = google_auth.SCOPES
TOKEN_PATH = google_auth.TOKEN_PATH
CREDS_PATH = google_auth.CREDS_PATH

GOOGLE_COLORS = {
    "1": "#7986cb", "2": "#33b679", "3": "#8e24aa", "4": "#e67c73",
    "5": "#f6bf26", "6": "#f4511e", "7": "#039be5", "8": "#616161",
    "9": "#3f51b5", "10": "#0b8043", "11": "#d50000",
}


def is_available():
    """True when this computer is signed in to Google."""
    return google_auth.has_client() and google_auth.is_signed_in()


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
    now = datetime.datetime.utcnow()
    # A wide window covers everything a user is likely to have, past and future.
    time_min = (now - datetime.timedelta(days=365 * 20)).isoformat() + "Z"
    time_max = (now + datetime.timedelta(days=365 * 20)).isoformat() + "Z"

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
        start = e.get("start", {}).get("dateTime") or e.get("start", {}).get("date")
        if not start:
            continue
        date_str = start[:10]
        title = e.get("summary", "(no title)")
        time_str = ""
        if "T" in start:
            time_str = start[11:16]
        cid = e.get("colorId")
        color = GOOGLE_COLORS.get(cid, default_color) if cid else default_color
        task = {"title": title, "color": color,
                "time": time_str, "done": False, "source": source}
        end = e.get("end", {}).get("dateTime") or ""
        if "T" in end:
            task["end"] = end[11:16]
        link = e.get("hangoutLink") or ""
        if not link:
            from integrations.ics_events import meeting_link
            entry = (e.get("conferenceData") or {}).get("entryPoints") or []
            link = next((p.get("uri", "") for p in entry
                         if p.get("entryPointType") == "video"), "") or meeting_link(
                e.get("location"), e.get("description"))
        if link:
            task["link"] = link
        out.setdefault(date_str, []).append(task)
    return out
