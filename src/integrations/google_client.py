"""The Google sign-in key that ships with this app.

The key is not kept in the public repository. The release build writes it to
_google_key.py (ignored by git) from the repository's Actions secrets
GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET; see scripts/write_google_key.py.
For a local run, set CAL_GOOGLE_CLIENT_ID and CAL_GOOGLE_CLIENT_SECRET in the
environment, or run scripts/write_google_key.py once with them set.

Google treats the secret of a "Desktop app" client as not truly secret (an
installed app cannot hide it), but keeping it out of the public source stops
anyone copying it into their own app. Do not reuse this client for a server.
"""
import os

try:
    from . import _google_key as _key
except Exception:
    _key = None

CLIENT_ID = (os.environ.get("CAL_GOOGLE_CLIENT_ID")
             or getattr(_key, "CLIENT_ID", "") or "").strip()
CLIENT_SECRET = (os.environ.get("CAL_GOOGLE_CLIENT_SECRET")
                 or getattr(_key, "CLIENT_SECRET", "") or "").strip()

AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
CERT_URI = "https://www.googleapis.com/oauth2/v1/certs"


def config():
    """The Google client data, or None when no key is in the app yet."""
    if not CLIENT_ID or not CLIENT_SECRET:
        return None
    return {"installed": {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "auth_uri": AUTH_URI,
        "token_uri": TOKEN_URI,
        "auth_provider_x509_cert_url": CERT_URI,
        "redirect_uris": ["http://localhost"],
    }}


def is_configured():
    return config() is not None
