"""Apple iCloud calendar access through CalDAV.

Apple does not offer a simple OAuth flow for third-party desktop apps, so the
user signs in with an Apple ID and an app-specific password. The password is
created at https://account.apple.com after turning on two-factor authentication.

iCloud answers with XML that uses default namespaces (``<response>`` rather
than ``<d:response>``) and sends each account to its own server
(``pNN-caldav.icloud.com``), so replies are read with a real XML parser and
every href is resolved against the URL it came from.
"""
import base64
import datetime
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE_URL = "https://caldav.icloud.com/"

DAV = "{DAV:}"
CAL = "{urn:ietf:params:xml:ns:caldav}"
APPLE = "{http://apple.com/ns/ical/}"

# Same window as the other calendar types.
PAST_DAYS = 60
FUTURE_DAYS = 366


def _ssl_context():
    from net import ssl_context
    return ssl_context()


def clean_password(pwd):
    """App-specific passwords are often pasted with spaces or line breaks."""
    return "".join((pwd or "").split())


def _request(url, username, password, method="GET", body=None, depth=None,
             _hops=0):
    req = urllib.request.Request(url, data=body, method=method)
    token = base64.b64encode((username + ":" + clean_password(password))
                             .encode()).decode()
    req.add_header("Authorization", "Basic " + token)
    req.add_header("Content-Type", "application/xml; charset=utf-8")
    if depth is not None:
        req.add_header("Depth", str(depth))
    try:
        with urllib.request.urlopen(req, timeout=30,
                                    context=_ssl_context()) as r:
            return r.geturl(), r.read()
    except urllib.error.HTTPError as e:
        # urllib only follows redirects for GET, CalDAV uses PROPFIND/REPORT.
        loc = e.headers.get("Location") if e.headers else None
        if e.code in (301, 302, 307, 308) and loc and _hops < 5:
            return _request(urllib.parse.urljoin(url, loc), username, password,
                            method, body, depth, _hops + 1)
        if e.code == 401:
            raise RuntimeError(
                "Apple rejected the sign-in. Use your Apple ID email and an "
                "app-specific password from account.apple.com, not your "
                "normal Apple password.")
        if e.code == 403:
            raise RuntimeError("Apple refused access to this calendar (403).")
        if e.code == 404:
            raise RuntimeError("This Apple calendar no longer exists (404).")
        raise RuntimeError(f"Apple calendar error {e.code}")


def _xml(data):
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        raise RuntimeError("Apple sent a reply the app could not read.")


def _propfind(url, username, password, props, depth=0):
    body = ('<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"'
            ' xmlns:a="http://apple.com/ns/ical/"><d:prop>' + props +
            '</d:prop></d:propfind>')
    final_url, data = _request(url, username, password, "PROPFIND",
                               body.encode(), depth)
    return final_url, _xml(data)


def _href_in(root, prop_tag, base):
    for el in root.iter(prop_tag):
        href = el.find(DAV + "href")
        if href is not None and (href.text or "").strip():
            return urllib.parse.urljoin(base, href.text.strip())
    return None


def _calendar_home(username, password):
    url, root = _propfind(BASE_URL, username, password,
                          "<d:current-user-principal/>")
    principal = _href_in(root, DAV + "current-user-principal", url)
    if not principal:
        raise RuntimeError("Could not find the Apple account.")
    url, root = _propfind(principal, username, password,
                          "<c:calendar-home-set/>")
    home = _href_in(root, CAL + "calendar-home-set", url)
    if not home:
        raise RuntimeError("Could not find the Apple calendars.")
    return home


def _color(text):
    """Apple colours look like #RRGGBBAA; keep #RRGGBB."""
    t = (text or "").strip()
    if t.startswith("#") and len(t) in (7, 9):
        return t[:7]
    return ""


def list_calendars(username, password):
    """[(name, url, colour)] for each event calendar on the account.

    Reminders lists, the inbox/outbox and other non-event collections are
    left out.
    """
    home = _calendar_home(username, password)
    url, root = _propfind(home, username, password,
                          "<d:displayname/><d:resourcetype/>"
                          "<c:supported-calendar-component-set/>"
                          "<a:calendar-color/>", depth=1)
    out, seen = [], set()
    for resp in root.iter(DAV + "response"):
        href = resp.find(DAV + "href")
        if href is None or not (href.text or "").strip():
            continue
        cal_url = urllib.parse.urljoin(url, href.text.strip())
        if cal_url.rstrip("/") == home.rstrip("/") or cal_url in seen:
            continue
        rtype = resp.find(".//" + DAV + "resourcetype")
        if rtype is None or rtype.find(CAL + "calendar") is None:
            continue
        comps = resp.find(".//" + CAL + "supported-calendar-component-set")
        if comps is not None and len(comps):
            names = {c.get("name", "").upper() for c in comps}
            if "VEVENT" not in names:
                continue
        name_el = resp.find(".//" + DAV + "displayname")
        name = (name_el.text or "").strip() if name_el is not None else ""
        color_el = resp.find(".//" + APPLE + "calendar-color")
        color = _color(color_el.text if color_el is not None else "")
        seen.add(cal_url)
        out.append((name or "Apple Calendar", cal_url, color))
    if not out:
        raise RuntimeError("No calendars found on this Apple account.")
    return out


def _time_range(today):
    start = today - datetime.timedelta(days=PAST_DAYS)
    end = today + datetime.timedelta(days=FUTURE_DAYS)
    return start.strftime("%Y%m%dT000000Z"), end.strftime("%Y%m%dT000000Z")


def fetch_events(username, password, calendar_url, source="apple",
                 default_color="#9ece6a", today=None):
    """Return {date_str: [event dict]} for one Apple calendar."""
    today = today or datetime.date.today()
    start, end = _time_range(today)
    body = ('<?xml version="1.0" encoding="utf-8"?>'
            '<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
            '<d:prop><d:getetag/><c:calendar-data/></d:prop>'
            '<c:filter><c:comp-filter name="VCALENDAR">'
            '<c:comp-filter name="VEVENT">'
            '<c:time-range start="' + start + '" end="' + end + '"/>'
            '</c:comp-filter></c:comp-filter></c:filter>'
            '</c:calendar-query>')
    _, data = _request(calendar_url, username, password, "REPORT",
                       body.encode(), 1)
    root = _xml(data)
    from integrations.ics_events import events_from_text
    out = {}
    # Each event lives in its own VCALENDAR (with its own time zones), so
    # parse them one by one; one broken event does not lose the rest.
    for el in root.iter(CAL + "calendar-data"):
        text = (el.text or "").strip()
        if "BEGIN:VCALENDAR" not in text:
            continue
        try:
            evs = events_from_text(text, source, default_color, today)
        except Exception:
            continue
        for day, items in (evs or {}).items():
            out.setdefault(day, []).extend(items)
    return out
