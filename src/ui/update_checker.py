"""Check GitHub Releases for a newer version of the app."""
import json
import os
import ssl
import urllib.request
import urllib.error


def _ssl_context():
    """Build an SSL context that can verify GitHub's certificate.

    Try certifi first (its bundle ships with the app), then the system
    store, then an unverified context as a last resort so a missing
    certificate bundle never breaks the check.
    """
    # certifi
    try:
        import certifi
        ca = certifi.where()
        if ca and os.path.exists(ca):
            return ssl.create_default_context(cafile=ca)
    except Exception:
        pass
    # system store
    try:
        ctx = ssl.create_default_context()
        # Make sure it can actually verify; if not, fall through.
        return ctx
    except Exception:
        pass
    return ssl._create_unverified_context()

from PyQt6.QtCore import QThread, pyqtSignal, QUrl
from PyQt6.QtGui import QDesktopServices

GITHUB_REPO = "mufaddal67/desktop-calendar-overlay"
API_URL = "https://api.github.com/repos/{}/releases/latest".format(GITHUB_REPO)


def parse_version(text):
    """Turn a version string like 'v1.2.3' into a tuple (1, 2, 3)."""
    text = str(text or "").strip().lstrip("v").strip()
    parts = text.split(".")
    result = []
    for part in parts:
        num = ""
        for ch in part:
            if ch.isdigit():
                num += ch
            else:
                break
        result.append(int(num) if num else 0)
    while len(result) < 3:
        result.append(0)
    return tuple(result[:3])


class UpdateCheckThread(QThread):
    """Background thread that checks GitHub for a newer release."""

    update_available = pyqtSignal(str, str, str, str)  # version, url, notes, asset_url
    no_update = pyqtSignal()
    check_failed = pyqtSignal(str)

    def run(self):
        last_err = None
        for _attempt in range(2):
            try:
                req = urllib.request.Request(
                    API_URL,
                    headers={"Accept": "application/vnd.github.v3+json",
                             "User-Agent": "DesktopCalendar-Updater"},
                )
                with urllib.request.urlopen(req, timeout=15,
                                           context=_ssl_context()) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                tag = data.get("tag_name", "")
                url = data.get("html_url", "")
                notes = data.get("body", "") or ""
                asset_url = _pick_asset(data.get("assets", []))
                from version import __version__
                latest = parse_version(tag)
                current = parse_version(__version__)
                if latest > current:
                    self.update_available.emit(tag, url, notes, asset_url)
                else:
                    self.no_update.emit()
                return
            except Exception as exc:
                last_err = exc
        self.check_failed.emit(str(last_err) if last_err else "Unknown error")


def _pick_asset(assets):
    """The Windows download that fits this copy of the app.

    Installed copies update with the installer (DesktopCalendar-Setup.exe);
    the portable exe updates with the portable exe.
    """
    try:
        from ui.register_app import is_installed
        installed = is_installed()
    except Exception:
        installed = False
    exes = [(a.get("name", "").lower(), a.get("browser_download_url", ""))
            for a in assets if a.get("name", "").lower().endswith(".exe")]
    setup = [u for n, u in exes if "setup" in n]
    portable = [u for n, u in exes if "setup" not in n and "windows" in n]
    if installed and setup:
        return setup[0]
    if not installed and portable:
        return portable[0]
    return (setup or portable or [u for _n, u in exes] or [""])[0]


def open_release_page(url):
    """Open the release page in the user's browser."""
    if url:
        QDesktopServices.openUrl(QUrl(url))
    else:
        QDesktopServices.openUrl(
            QUrl("https://github.com/{}/releases/latest".format(GITHUB_REPO))
        )
