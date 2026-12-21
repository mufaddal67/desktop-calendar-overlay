"""Weather for the desktop calendar.

Location comes from the computer's network (no sign-in needed). Weather data
comes from Open-Meteo, which needs no API key. Everything here is best
effort: a failed request leaves the previous data in place.
"""
import json
import urllib.request
import urllib.error


def get_location():
    """Return (lat, lon) from the network, or (None, None)."""
    # ipapi.co is free and needs no key. Fall back to ip-api.com.
    for url in ("https://ipapi.co/json/", "http://ip-api.com/json/"):
        try:
            with urllib.request.urlopen(url, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            lat = data.get("latitude") or data.get("lat")
            lon = data.get("longitude") or data.get("lon")
            if lat is not None and lon is not None:
                return float(lat), float(lon)
        except Exception:
            continue
    return None, None


def _wmo(code):
    """Map a WMO weather code to a short condition name."""
    code = int(code) if code is not None else 0
    if code == 0:
        return "clear"
    if code in (1, 2):
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "storm"
    return "cloudy"


def get_weather(lat, lon):
    """Return a dict: temp (float), condition (str), code (int). Or None."""
    if lat is None or lon is None:
        return None
    url = ("https://api.open-meteo.com/v1/forecast"
           "?latitude={lat}&longitude={lon}"
           "&current=temperature_2m,weather_code"
           "&timezone=auto").format(lat=lat, lon=lon)
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        cur = data.get("current") or {}
        temp = cur.get("temperature_2m")
        code = cur.get("weather_code")
        if temp is None:
            return None
        return {"temp": float(temp), "code": code, "condition": _wmo(code)}
    except Exception:
        return None
