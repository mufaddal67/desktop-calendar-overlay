"""The Google sign-in key that ships with this app.

Paste the client ID and the client secret of your own OAuth client here, once.
Make that client in Google Cloud with the type "Desktop app".
After that a user only presses "Sign in with Google" and approves in the
browser. No key file and no Google Cloud setup on the user's side.

The secret of a desktop app is not a real secret. Google says installed apps
cannot keep secrets, so the value is public by design. Do not reuse this client
for a web server app.

You can also set CAL_GOOGLE_CLIENT_ID and CAL_GOOGLE_CLIENT_SECRET in the
environment, for a test without an edit.
"""
import os

CLIENT_ID = os.environ.get("CAL_GOOGLE_CLIENT_ID", "330211250666-im9efshdqougaodubju0l3kb3lrm9nub.apps.googleusercontent.com").strip()
CLIENT_SECRET = os.environ.get("CAL_GOOGLE_CLIENT_SECRET", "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").strip()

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
