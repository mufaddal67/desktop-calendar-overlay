"""Google Calendar sync (optional). Requires credentials.json in cwd."""
import os
import datetime

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
TOKEN_PATH = os.path.join(os.path.expanduser("~"), ".desktop_calendar_token.json")
CREDS_PATH = os.path.join(os.getcwd(), "credentials.json")


def is_available():
    return os.path.exists(CREDS_PATH)


def fetch_events(days=42):
    """Return dict date_str -> list of {title, color, time}."""
    if not is_available():
        return {}
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
    except Exception:
        return {}

    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w") as f:
            f.write(creds.to_json())

    service = build("calendar", "v3", credentials=creds)
    now = datetime.datetime.utcnow()
    time_min = now.replace(day=1, hour=0, minute=0, second=0).isoformat() + "Z"
    time_max = (now.replace(day=1) + datetime.timedelta(days=days)).isoformat() + "Z"
    # simpler: next 60 days
    time_min = now.isoformat() + "Z"
    time_max = (now + datetime.timedelta(days=60)).isoformat() + "Z"

    from config import load as load_config
    cal_id = load_config().get("google_calendar_id", "primary")
    events_result = service.events().list(
        calendarId=cal_id, timeMin=time_min, timeMax=time_max,
        maxResults=250, singleEvents=True, orderBy="startTime").execute()
    events = events_result.get("items", [])

    out = {}
    colors = load_config().get("task_colors", ["#7aa2f7"])
    for i, e in enumerate(events):
        start = e.get("start", {}).get("dateTime") or e.get("start", {}).get("date")
        if not start:
            continue
        date_str = start[:10]
        title = e.get("summary", "(no title)")
        time_str = ""
        if "T" in start:
            time_str = start[11:16]
        out.setdefault(date_str, []).append({
            "title": title, "color": colors[i % len(colors)],
            "time": time_str, "done": False, "source": "google",
        })
    return out
