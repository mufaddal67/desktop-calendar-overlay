"""Google sign-in for the calendar.

One sign-in per computer. The key file and the token live in your home folder,
so they survive app updates.
"""
import json
import os
import shutil

from . import google_client

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
HOME = os.path.expanduser("~")
TOKEN_PATH = os.path.join(HOME, ".desktop_calendar_token.json")
CREDS_PATH = os.path.join(HOME, ".desktop_calendar_credentials.json")

APP_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _candidate_files():
    env = os.environ.get("CAL_GOOGLE_CREDENTIALS")
    out = []
    if env:
        out.append(env)
    out += [CREDS_PATH,
            os.path.join(APP_DIR, "credentials.json"),
            os.path.join(os.getcwd(), "credentials.json"),
            os.path.join(HOME, "credentials.json"),
            os.path.join(HOME, "Downloads", "credentials.json")]
    return out


def client_file():
    """Return the Google key file (client secrets) if it is on this computer."""
    for path in _candidate_files():
        if path and os.path.isfile(path):
            return path
    return None


def client_config():
    """The app's own key when it has one, else a key file on this computer."""
    cfg = google_client.config()
    if cfg:
        return cfg
    path = client_file()
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return None
    return data if ("installed" in data or "web" in data) else None


def has_client():
    """True when the user can sign in without making a key file."""
    return client_config() is not None


def uses_app_key():
    """True when the key ships with the app, so there is nothing to set up."""
    return google_client.is_configured()


def save_client_file(path):
    """Keep a copy of the key file next to the settings file."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not ("installed" in data or "web" in data):
        raise ValueError("This is not a Google OAuth client file.")
    shutil.copyfile(path, CREDS_PATH)
    return CREDS_PATH


def _save_token(creds):
    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    if os.name != "nt":
        try:
            os.chmod(TOKEN_PATH, 0o600)    # only this user may read it
        except OSError:
            pass


def is_signed_in():
    """True when a saved token can be used. Refreshes it when needed."""
    return load_credentials() is not None


def load_credentials():
    """Return usable Google credentials, or None. No browser window opens."""
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
    except Exception:
        return None
    if not os.path.isfile(TOKEN_PATH):
        return None
    try:
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    except Exception:
        return None
    if creds.valid:
        return creds
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save_token(creds)
            return creds
        except Exception as e:
            from google.auth import exceptions as gexc
            if (isinstance(e, gexc.RefreshError)
                    and not getattr(e, "retryable", False)
                    and "invalid_grant" in str(e)):
                # Google refused the sign-in (revoked, password changed, or
                # the 7-day limit of an app still in "Testing"). Forget it,
                # so Settings shows "Sign in" instead of a sign-in that
                # silently never works.
                sign_out()
                return None
            # No network yet (just woke from sleep, Wi-Fi still joining):
            # still signed in. The next sync refreshes the token itself.
            return creds
    return creds if creds.valid else None


def sign_in():
    """Open the browser, let the user approve, and save the token."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    cfg = client_config()
    if not cfg:
        raise RuntimeError("Google sign-in is not set up yet. The app needs its "
                           "Google key, or a key file (credentials.json).")
    flow = InstalledAppFlow.from_client_config(cfg, SCOPES)
    creds = flow.run_local_server(
        port=0,
        open_browser=True,
        authorization_prompt_message="A browser window opened. Approve the "
                                      "access for Desktop Calendar, then come back here.",
        success_message="Done. You can close this tab and go back to the calendar.")
    _save_token(creds)
    return creds


def sign_out():
    try:
        os.remove(TOKEN_PATH)
    except OSError:
        pass


def _service():
    creds = load_credentials()
    if creds is None:
        raise RuntimeError("Not signed in to Google.")
    from googleapiclient.discovery import build
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def list_calendars():
    """All calendars of the signed-in account: [{value, name, color, primary}]."""
    service = _service()
    out = []
    token = None
    while True:
        res = service.calendarList().list(pageToken=token).execute()
        for c in res.get("items", []):
            out.append({
                "value": c.get("id"),
                "name": c.get("summaryOverride") or c.get("summary") or c.get("id"),
                "color": (c.get("backgroundColor") or "#7aa2f7").lower(),
                "primary": bool(c.get("primary")),
            })
        token = res.get("nextPageToken")
        if not token:
            break
    out.sort(key=lambda c: (not c["primary"], c["name"].lower()))
    return out


def account_email():
    """The signed-in address, for display."""
    try:
        for c in list_calendars():
            if c["primary"]:
                return c["value"]
    except Exception:
        pass
    try:
        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("client_id") and "" or ""
    except Exception:
        return ""
