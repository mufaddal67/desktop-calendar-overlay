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
    out = {}
    for block in text.split("BEGIN:VEVENT"):
        if "END:VEVENT" not in block:
            continue
        summary = ""
        dtstart = ""
        color = default_color
        m = re.search(r"SUMMARY:(.*)", block)
        if m:
            summary = m.group(1).strip()
        m = re.search(r"DTSTART[^:]*:(\d{8}(?:T\d{6})?)", block)
        if m:
            dtstart = m.group(1)
        m = re.search(r"COLOR:(.*)", block)
        if m:
            color = m.group(1).strip() or color
        if not dtstart:
            continue
        date_str = f"{dtstart[0:4]}-{dtstart[4:6]}-{dtstart[6:8]}"
        time_str = ""
        if "T" in dtstart:
            time_str = f"{dtstart[9:11]}:{dtstart[11:13]}"
        out.setdefault(date_str, []).append(
            {"title": summary or "(event)", "color": color, "time": time_str,
             "done": False, "source": source})
    return out
