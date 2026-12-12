"""iCal (.ics) loader for local files and remote URLs (Outlook/Apple/Google export)."""
import os, datetime, re, ssl, urllib.request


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


def _fetch_text(path_or_url):
    # iCloud and Outlook hand out webcal:// links: the same feed over https.
    if path_or_url.lower().startswith("webcal://"):
        path_or_url = "https://" + path_or_url[len("webcal://"):]
    if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
        with urllib.request.urlopen(path_or_url, timeout=20,
                                   context=_ssl_context()) as r:
            return r.read().decode("utf-8", errors="ignore")
    if os.path.exists(path_or_url):
        with open(path_or_url, encoding="utf-8", errors="ignore") as f:
            return f.read()
    return ""


def parse_ics(path_or_url, source="ical", default_color=None):
    text = _fetch_text(path_or_url)
    if not text:
        return {}
    from config import load as load_config
    cfg = load_config()
    if default_color is None:
        default_color = cfg.get("source_colors", {}).get(source, "#9ece6a")
    from integrations.ics_events import events_from_text
    return events_from_text(text, source, default_color)
