"""Minimal iCal (.ics) loader for local calendar files."""
import os, datetime, re


def parse_ics(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8", errors="ignore") as f:
        text = f.read()
    out = {}
    color = "#7aa2f7"
    for block in text.split("BEGIN:VEVENT"):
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
            {"title": summary or "(event)", "color": color, "time": time_str,
             "done": False, "source": "ical"})
    return out
