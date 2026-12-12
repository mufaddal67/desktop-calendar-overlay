"""Apple iCloud calendar access through CalDAV.

Apple does not offer a simple OAuth flow for third-party desktop apps, so the
user signs in with an Apple ID and an app-specific password. The password is
created at https://account.apple.com after turning on two-factor authentication.
"""
import base64
import datetime
import re
import ssl
import urllib.request
import urllib.error


def _ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    try:
        return ssl.create_default_context()
    except Exception:
        return ssl._create_unverified_context()

BASE_URL = "https://caldav.icloud.com/"


def _request(url, username, password, method="GET", body=None, depth=None):
    req = urllib.request.Request(url, data=body, method=method)
    token = base64.b64encode((username + ":" + password).encode()).decode()
    req.add_header("Authorization", "Basic " + token)
    req.add_header("Content-Type", "application/xml; charset=utf-8")
    if depth is not None:
        req.add_header("Depth", str(depth))
    try:
        with urllib.request.urlopen(req, timeout=30,
                                    context=_ssl_context()) as r:
            return r.status, r.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        try:
            text = e.read().decode("utf-8", errors="ignore")
        except Exception:
            text = ""
        raise RuntimeError(f"HTTP {e.code}: {text[:200]}")


def _propfind(url, username, password, body, depth=0):
    return _request(url, username, password, method="PROPFIND", body=body.encode(),
                    depth=depth)


def _current_principal(url, username, password):
    body = ('<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:">'
            '<d:prop><d:current-user-principal/></d:prop>'
            '</d:propfind>')
    status, text = _propfind(url, username, password, body, depth=0)
    m = re.search(r"<[^>]*current-user-principal[^>]*>.*?<[^>]*href[^>]*>([^<]+)</[^>]*href>", text, re.S)
    if not m:
        # fallback: any href inside
        m = re.search(r"<d:href>([^<]+)</d:href>", text)
    if not m:
        raise RuntimeError("Could not find the Apple account principal.")
    href = m.group(1).strip()
    if href.startswith("http"):
        return href
    return url.rstrip("/") + "/" + href.lstrip("/")


def _calendar_home(principal_url, username, password):
    body = ('<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
            '<d:prop><c:calendar-home-set/></d:prop>'
            '</d:propfind>')
    status, text = _propfind(principal_url, username, password, body, depth=0)
    m = re.search(r"<[^>]*calendar-home-set[^>]*>.*?<[^>]*href[^>]*>([^<]+)</[^>]*href>", text, re.S)
    if not m:
        m = re.search(r"<d:href>([^<]+)</d:href>", text)
    if not m:
        raise RuntimeError("Could not find the Apple calendar home.")
    href = m.group(1).strip()
    if href.startswith("http"):
        return href
    base = principal_url.split("/")[0] + "//" + principal_url.split("/")[2]
    return base + href


def list_calendars(username, password):
    """Return a list of (name, url) for the calendars on this account."""
    principal = _current_principal(BASE_URL, username, password)
    home = _calendar_home(principal, username, password)
    body = ('<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
            '<d:prop><d:displayname/><d:resourcetype/></d:prop>'
            '</d:propfind>')
    status, text = _propfind(home, username, password, body, depth=1)
    calendars = []
    # split into response blocks
    for block in re.findall(r"<d:response>(.*?)</d:response>", text, re.S):
        href_m = re.search(r"<d:href>([^<]+)</d:href>", block)
        if not href_m:
            continue
        href = href_m.group(1).strip()
        if href.rstrip("/") == home.rstrip("/"):
            continue
        if "calendar" not in block.lower():
            continue
        # must be a calendar collection
        if "<c:calendar" not in block and "calendar" not in block:
            continue
        name_m = re.search(r"<d:displayname>([^<]*)</d:displayname>", block)
        name = name_m.group(1).strip() if name_m else href.rstrip("/").split("/")[-1]
        url = href if href.startswith("http") else (home.rstrip("/") + "/" + href.lstrip("/"))
        # build absolute url
        if not url.startswith("http"):
            base = home.split("/")[0] + "//" + home.split("/")[2]
            url = base + url
        calendars.append((name, url))
    # dedupe
    seen = set()
    out = []
    for name, url in calendars:
        if url in seen:
            continue
        seen.add(url)
        out.append((name, url))
    if not out:
        raise RuntimeError("No calendars found on this Apple account.")
    return out


def _time_range():
    now = datetime.datetime.now()
    start = now - datetime.timedelta(days=365 * 20)
    end = now + datetime.timedelta(days=365 * 20)
    def fmt(d):
        return d.strftime("%Y%m%dT%H%M%SZ")
    return fmt(start), fmt(end)


def fetch_events(username, password, calendar_url, source="apple",
                default_color="#9ece6a"):
    """Return {date_str: [event dict]} for one Apple calendar."""
    start, end = _time_range()
    body = ('<?xml version="1.0" encoding="utf-8"?>'
            '<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
            '<d:prop><d:getetag/><c:calendar-data/></d:prop>'
            '<c:filter><c:comp-filter name="VCALENDAR">'
            '<c:comp-filter name="VEVENT">'
            '<c:time-range start="' + start + '" end="' + end + '"/>'
            '</c:comp-filter></c:comp-filter></c:filter>'
            '</c:calendar-query>')
    status, text = _request(calendar_url, username, password, method="REPORT",
                            body=body.encode(), depth=1)
    # collect calendar-data blocks (may be CDATA or plain)
    data_blocks = re.findall(r"<c:calendar-data[^>]*>(.*?)</c:calendar-data>",
                             text, re.S)
    if not data_blocks:
        data_blocks = [text]
    combined = "\n".join(data_blocks)
    # unescape CDATA
    combined = combined.replace("<![CDATA[", "").replace("]]>", "")
    out = {}
    for block in combined.split("BEGIN:VEVENT"):
        if "END:VEVENT" not in block:
            continue
        summary = ""
        dtstart = ""
        m = re.search(r"SUMMARY:(.*)", block)
        if m:
            summary = m.group(1).strip()
        m = re.search(r"DTSTART[^:]*:(\d{8}(?:T\d{6})?)", block)
        if m:
            dtstart = m.group(1)
        if not dtstart:
            continue
        date_str = f"{dtstart[0:4]}-{dtstart[4:6]}-{dtstart[6:8]}"
        time_str = ""
        if "T" in dtstart:
            time_str = f"{dtstart[9:11]}:{dtstart[11:13]}"
        out.setdefault(date_str, []).append(
            {"title": summary or "(event)", "color": default_color,
             "time": time_str, "done": False, "source": source})
    return out
