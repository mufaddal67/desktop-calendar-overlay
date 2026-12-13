"""Outlook / Microsoft 365 calendars through Microsoft Graph.

Sign-in is the standard Microsoft one for desktop apps: the browser opens the
Microsoft sign-in page, the person picks their account and presses Accept, and
the browser comes back to a tiny server on this computer (http://localhost)
with a one-time code. The app trades it for a token. No password ever passes
through the app, and there is no secret in it (PKCE public client).

Works for personal accounts (outlook.com, hotmail, live) and work or school
accounts (Microsoft 365).

The app needs an "Application (client) ID" from a free app registration in
Microsoft Entra (Azure). Put it in CLIENT_ID below for builds, or the person
can paste one in Settings (saved as "ms_client_id" in the settings file).
"""
import base64
import datetime
import hashlib
import http.server
import json
import os
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

# The app's own registration. Empty until one is made: see README.
CLIENT_ID = "f62c5c13-aaed-4868-aabc-bc357b2446e3"  # public client, not a secret

AUTHORITY = "https://login.microsoftonline.com/common/oauth2/v2.0"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = "offline_access User.Read Calendars.Read"
TOKEN_PATH = os.path.join(os.path.expanduser("~"), ".desktop_calendar_ms_token.json")

PAST_DAYS = 60
FUTURE_DAYS = 366

_lock = threading.Lock()


def _ssl():
    from net import ssl_context
    return ssl_context()


def client_id():
    """The Microsoft app ID. One someone set themselves wins, so a sign-in
    made with it keeps working; otherwise the app's own ID."""
    env = os.environ.get("CAL_MS_CLIENT_ID", "").strip()
    if env:
        return env
    try:
        from config import load
        own = str(load().get("ms_client_id") or "").strip()
        if own:
            return own
    except Exception:
        pass
    return CLIENT_ID


def has_client():
    return bool(client_id())


def is_signed_in():
    return os.path.exists(TOKEN_PATH)


def sign_out():
    try:
        os.remove(TOKEN_PATH)
    except OSError:
        pass


# ---------- tokens ----------
def _post_token(data):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(AUTHORITY + "/token", data=body, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=30, context=_ssl()) as r:
            tok = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        code = ""
        try:
            err = json.loads(e.read().decode())
            code = str(err.get("error") or "")
            msg = err.get("error_description") or code or str(e)
        except Exception:
            msg = str(e)
        if code == "invalid_grant" and data.get("grant_type") == "refresh_token":
            # The sign-in expired or was revoked: forget it, so Settings
            # shows "Sign in" again instead of failing on every sync.
            sign_out()
            raise RuntimeError("Outlook sign-in needed")
        raise RuntimeError(msg.split("\r\n")[0])
    tok["expires_at"] = time.time() + int(tok.get("expires_in", 3600)) - 60
    return tok


def _save(tok):
    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
        json.dump(tok, f)
    try:
        os.chmod(TOKEN_PATH, 0o600)
    except OSError:
        pass


def _load():
    try:
        with open(TOKEN_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def access_token():
    """A valid access token, refreshed when needed. Raises if signed out."""
    with _lock:
        tok = _load()
        if not tok:
            raise RuntimeError("Outlook sign-in needed")
        if tok.get("expires_at", 0) > time.time():
            return tok["access_token"]
        if not tok.get("refresh_token"):
            raise RuntimeError("Outlook sign-in needed")
        new = _post_token({"client_id": client_id(), "grant_type": "refresh_token",
                           "refresh_token": tok["refresh_token"], "scope": SCOPES})
        if not new.get("refresh_token"):
            new["refresh_token"] = tok["refresh_token"]
        _save(new)
        return new["access_token"]


# ---------- browser sign-in ----------
_DONE_PAGE = (b"<!doctype html><meta charset=utf-8><title>Desktop Calendar</title>"
              b"<body style='font:16px system-ui;text-align:center;padding:60px'>"
              b"<h2>%s</h2><p>You can close this tab and go back to Desktop Calendar.</p>")


def sign_in(timeout=300, open_browser=webbrowser.open):
    """Open the Microsoft sign-in page and wait for the answer. Blocks."""
    cid = client_id()
    if not cid:
        raise RuntimeError("No Microsoft app ID set")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] != state:
                self.send_response(400)
                self.end_headers()
                return
            result["code"] = q.get("code", [""])[0]
            result["error"] = q.get("error_description", q.get("error", [""]))[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = b"Signed in to Outlook" if result["code"] else b"Sign-in was not finished"
            self.wfile.write(_DONE_PAGE % msg)

        def log_message(self, *args):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    redirect = f"http://localhost:{port}"
    url = AUTHORITY + "/authorize?" + urllib.parse.urlencode({
        "client_id": cid, "response_type": "code", "redirect_uri": redirect,
        "response_mode": "query", "scope": SCOPES, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
        "prompt": "select_account"})
    open_browser(url)
    srv.timeout = 1
    end = time.time() + timeout
    try:
        while "code" not in result and time.time() < end:
            srv.handle_request()
    finally:
        srv.server_close()
    if not result.get("code"):
        raise RuntimeError(result.get("error") or "Sign-in timed out")
    tok = _post_token({"client_id": cid, "grant_type": "authorization_code",
                       "code": result["code"], "redirect_uri": redirect,
                       "code_verifier": verifier, "scope": SCOPES})
    _save(tok)
    return tok


# ---------- Graph ----------
def _get(url, headers=None):
    req = urllib.request.Request(url)
    req.add_header("Authorization", "Bearer " + access_token())
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30, context=_ssl()) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise RuntimeError("Outlook sign-in needed")
            # Microsoft throttles busy accounts; wait as asked and try again.
            if e.code in (429, 503, 504) and attempt < 2:
                try:
                    wait = min(30, int(e.headers.get("Retry-After") or 5))
                except ValueError:
                    wait = 5
                time.sleep(wait)
                continue
            raise RuntimeError(f"Outlook error {e.code}")


def account_name():
    try:
        me = _get(GRAPH + "/me?$select=displayName,userPrincipalName,mail")
        return me.get("mail") or me.get("userPrincipalName") or me.get("displayName") or ""
    except Exception:
        return ""


def list_calendars():
    """[(name, id, hex colour or "")] for every calendar on the account."""
    out = []
    url = GRAPH + "/me/calendars?$select=id,name,hexColor&$top=100"
    while url:
        data = _get(url)
        for c in data.get("value", []):
            out.append((c.get("name") or "Calendar", c["id"], c.get("hexColor") or ""))
        url = data.get("@odata.nextLink")
    return out


def _local(dt_str):
    """Graph time in UTC (we ask for UTC) -> naive local datetime."""
    s = dt_str.split(".")[0]
    dt = datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")
    return dt.replace(tzinfo=datetime.timezone.utc).astimezone().replace(tzinfo=None)


def _all_day_date(dt_str):
    """The date of an all-day event's start or end.

    With times asked for in UTC, Graph may move an all-day event made in
    another time zone off midnight (a Dubai all-day event on the 13th comes
    back as 20:00 on the 12th). Midnight means the date is as given; any other
    time is moved to local time and rounded to the nearest midnight.
    """
    if dt_str[11:19] in ("", "00:00:00"):
        return datetime.date.fromisoformat(dt_str[:10])
    return (_local(dt_str) + datetime.timedelta(hours=12)).date()


def fetch_events(calendar_id, source="outlook", default_color="#2ec5d3", today=None):
    """Return {date_str: [task]} for one Outlook calendar, repeats expanded."""
    from integrations.ics_events import meeting_link
    today = today or datetime.date.today()
    start = today - datetime.timedelta(days=PAST_DAYS)
    end = today + datetime.timedelta(days=FUTURE_DAYS)
    base = GRAPH + "/me/calendars/" + urllib.parse.quote(calendar_id, safe="") + "/calendarView"
    url = base + "?" + urllib.parse.urlencode({
        "startDateTime": start.isoformat() + "T00:00:00Z",
        "endDateTime": end.isoformat() + "T00:00:00Z",
        "$select": "subject,start,end,isAllDay,isCancelled,onlineMeeting,"
                   "onlineMeetingUrl,location,webLink,bodyPreview,responseStatus",
        "$top": "500"})
    headers = {"Prefer": 'outlook.timezone="UTC"'}
    out = {}
    while url:
        data = _get(url, headers)
        for e in data.get("value", []):
            if e.get("isCancelled"):
                continue
            if (e.get("responseStatus") or {}).get("response") == "declined":
                continue           # a meeting you said No to
            title = (e.get("subject") or "(event)").strip()
            link = ((e.get("onlineMeeting") or {}).get("joinUrl")
                    or e.get("onlineMeetingUrl")
                    or meeting_link((e.get("location") or {}).get("displayName"),
                                    e.get("bodyPreview")))
            s = (e.get("start") or {}).get("dateTime")
            en = (e.get("end") or {}).get("dateTime")
            if not s:
                continue
            task = {"title": title, "color": default_color or "#2ec5d3", "time": "",
                    "done": False, "source": source}
            if link:
                task["link"] = link
            if e.get("isAllDay"):
                # All-day events are dates; keep them as given.
                d0 = _all_day_date(s)
                d1 = _all_day_date(en) if en else d0
                days = max(1, (d1 - d0).days)
                for n in range(days if days <= 14 else 1):
                    out.setdefault((d0 + datetime.timedelta(days=n)).isoformat(),
                                   []).append(dict(task))
                continue
            ls = _local(s)
            task["time"] = ls.strftime("%H:%M")
            if en:
                task["end"] = _local(en).strftime("%H:%M")
            out.setdefault(ls.date().isoformat(), []).append(task)
        url = data.get("@odata.nextLink")
    return out
