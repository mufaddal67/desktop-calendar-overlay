"""HTTPS for the whole app, verified the way the computer itself verifies.

Some PCs fail with "CERTIFICATE_VERIFY_FAILED: unable to get issuer
certificate" when the app downloads from GitHub. Two common reasons:

- Antivirus (Avast, AVG, Kaspersky, ESET...) or a company network checks
  HTTPS traffic and signs it with its own certificate. Windows trusts that
  certificate, but the list bundled with Python (certifi) does not.
- A server leaves out a middle certificate. Windows fetches it by itself;
  Python's OpenSSL does not.

So the app asks the operating system to verify (truststore: Windows
CryptoAPI, macOS Keychain). If that is not available it trusts both the
system's certificates and certifi's. Verification is never switched off.
"""
import os
import ssl
import urllib.request

_ctx = None


def ssl_context():
    """One shared, verifying SSL context."""
    global _ctx
    if _ctx is not None:
        return _ctx
    ctx = None
    try:
        import truststore
        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        ctx = None
    if ctx is None:
        ctx = ssl.create_default_context()  # loads the Windows / system store
        try:
            import certifi
            ca = certifi.where()
            if ca and os.path.exists(ca):
                ctx.load_verify_locations(cafile=ca)
        except Exception:
            pass
    _ctx = ctx
    return ctx


def urlopen(url_or_request, timeout=30):
    return urllib.request.urlopen(url_or_request, timeout=timeout, context=ssl_context())


def download(url, path, progress=None, cancelled=None, chunk=256 * 1024):
    """Save url to path. progress(done, total) is called as it goes.

    Returns False if cancelled() turned true; raises on network errors.
    """
    req = urllib.request.Request(url, headers={"User-Agent": "DesktopCalendar-Updater"})
    with urlopen(req, timeout=60) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancelled is not None and cancelled():
                return False
            block = r.read(chunk)
            if not block:
                break
            f.write(block)
            done += len(block)
            if progress is not None:
                progress(done, total)
    return True
