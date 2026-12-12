"""Google sign-in window: connect the account, then pick calendars."""
import os
import threading

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QListWidget, QListWidgetItem,
                             QFileDialog, QMessageBox, QWidget, QFrame)

from ui.theme import settings_qss, apply_dark_title_bar, ink_for
from integrations import google_auth as ga

CLOUD_URL = "https://console.cloud.google.com/apis/credentials"


def explain_error(exc):
    """Plain-English headline and advice for a Google sign-in error."""
    text = " ".join(str(exc or "").lower().split())
    if "access_denied" in text or "cancel" in text or "denied" in text:
        return ("The approval was cancelled.",
                "Nothing changed on this computer. Press Sign in with Google "
                "again, choose your account and press Allow.")
    if ("invalid_client" in text or "deleted_client" in text
            or "unauthorized_client" in text):
        return ("Google does not accept the app's key.",
                "The key inside this copy of the app is wrong or was deleted. "
                "Ask the person who gave you the app for a new copy. "
                "You can also use your own key file.")
    if "redirect_uri" in text:
        return ("Google blocks where the sign-in comes back to.",
                "The app's key is not a \"Desktop app\" key. Ask the person "
                "who made the key to choose Desktop app in Google Cloud.")
    if "invalid_grant" in text or "revoked" in text or "expired" in text:
        return ("The saved sign-in is too old.",
                "Google ended the access. Press Sign in with Google and press "
                "Allow again.")
    if ("accessnotconfigured" in text or "has not been used" in text
            or "service_disabled" in text or "api is not enabled" in text):
        return ("The calendar service is switched off in Google Cloud.",
                "Ask the person who made the app's key to press Enable on "
                "Google Calendar API.")
    if "insufficient" in text or "forbidden" in text or "403" in text:
        return ("Google did not let the app read your calendars.",
                "Sign in again and keep the box for your calendar ticked on "
                "the Google page. If the box does not appear, remove Desktop "
                "Calendar at myaccount.google.com/permissions, then sign in again.")
    if "429" in text or "quota" in text or "rate limit" in text:
        return ("Google is busy with too many requests.",
                "Wait about a minute, then press Try again.")
    if ("connection" in text or "network" in text or "timed out" in text
            or "timeout" in text or "getaddrinfo" in text or "ssl" in text
            or "resolve" in text or "unreachable" in text):
        return ("There is no connection to Google.",
                "Check your internet connection, then press Try again.")
    if "not set up" in text or "no key" in text:
        return ("Google sign-in is not ready in this copy of the app.",
                "This copy has no Google key. Use a key file, or get a newer "
                "copy of the app from the person who gave it to you.")
    return ("Google did not finish the sign-in.",
            "Press Try again. If it still fails, sign out and sign in again.")
STEPS = [
    "Open the Google Cloud page below and sign in with the email you want.",
    "Make a project, for example \"Desktop Calendar\".",
    "Open APIs and services, find \"Google Calendar API\", press Enable.",
    "Open Credentials, press Create credentials, then OAuth client ID.",
    "Choose \"Desktop app\", press Create, then Download JSON.",
    "Choose that file here. Google asks you to approve the app once.",
]


class GoogleLoginDialog(QDialog):
    """Three states: set up the key file, sign in, pick calendars."""

    def __init__(self, parent=None, accent="#c1442e"):
        super().__init__(parent)
        self.accent = accent
        self.selected_calendars = []
        self._timer = None
        self._content = None
        self.setWindowTitle("Google Calendar")
        self.setMinimumSize(600, 480)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinimizeButtonHint)
        self.setStyleSheet(settings_qss(accent))
        self.setAcceptDrops(True)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(26, 22, 26, 20)
        self.root.setSpacing(14)
        self._refresh()

    # ---------- outer ----------
    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_title_bar(self)

    def _clear(self):
        if self._content is not None:
            self._content.setParent(None)
            self._content.deleteLater()
            self._content = None
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    def _page(self):
        self._clear()
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self._content = page
        self.root.addWidget(page)
        return page, lay

    def _header(self, lay, title, text):
        h = QLabel(title)
        h.setObjectName("AppTitle")
        lay.addWidget(h)
        sub = QLabel(text)
        sub.setObjectName("AppSubtitle")
        sub.setWordWrap(True)
        lay.addWidget(sub)

    def _refresh(self):
        if not ga.has_client():
            self._setup_page()
        elif not ga.is_signed_in():
            self._signin_page()
        else:
            self._calendars_page()

    def _one_press(self):
        """True when the app ships the Google key, so the user only approves."""
        try:
            return ga.uses_app_key()
        except Exception:
            return False

    # ---------- state 1: key file ----------
    def _setup_page(self):
        page, lay = self._page()
        self._header(lay, "Connect Google Calendar",
                     "Google asks each app for a small key file. You make it "
                     "once, in about two minutes, and the app keeps a copy.")

        card = QFrame()
        card.setStyleSheet("QFrame{background:#faf6ec;border:1px solid rgba(23,22,15,0.13);"
                           "border-radius:12px;}")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(16, 14, 16, 14)
        cv.setSpacing(8)
        for i, step in enumerate(STEPS, 1):
            row = QHBoxLayout()
            row.setSpacing(10)
            num = QLabel(str(i))
            num.setFixedSize(20, 20)
            num.setAlignment(Qt.AlignmentFlag.AlignCenter)
            num.setStyleSheet(f"background:{self.accent}; color:{ink_for(self.accent)};"
                              "border-radius:10px; font-size:10px; font-weight:700;")
            txt = QLabel(step)
            txt.setWordWrap(True)
            row.addWidget(num, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(txt, 1)
            cv.addLayout(row)
        lay.addWidget(card)
        lay.addStretch(1)

        row = QHBoxLayout()
        open_btn = QPushButton("Open the Google Cloud page")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(CLOUD_URL)))
        pick = QPushButton("Choose the key file...")
        pick.setObjectName("Primary")
        pick.clicked.connect(self._choose_file)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(open_btn)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(pick)
        lay.addLayout(row)

        hint = QLabel("You can also drop the file on this window. "
                      "If Google asks for the consent screen, choose External "
                      "and add your own email as a test user.\n\n"
                      "The app owner can remove this step for everyone: put the "
                      "client ID and secret in "
                      "src/integrations/google_client.py once, then every user "
                      "only presses Sign in with Google.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

    def _choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose the Google key file", "",
                                              "JSON files (*.json);;All files (*)")
        if path:
            self._use_file(path)

    def _use_file(self, path):
        try:
            ga.save_client_file(path)
        except Exception as e:
            QMessageBox.warning(self, "Key file", "Could not use this file.\n" + str(e))
            return
        self._signin_page()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".json"):
                self._use_file(path)
                return

    # ---------- state 2: sign in ----------
    def _signin_page(self):
        page, lay = self._page()
        if self._one_press():
            self._header(lay, "Connect your Google Calendar",
                         "Press the button below. Your browser opens. Choose your "
                         "Google account and press Allow. The calendar then fills "
                         "by itself.")
        else:
            self._header(lay, "Sign in with Google",
                         "Your browser opens for one approval. After that the app "
                         "reads your calendars by itself, like any other app.")
        note = QFrame()
        note.setStyleSheet("QFrame{background:#faf6ec;border:1px solid rgba(23,22,15,0.13);"
                           "border-radius:12px;}")
        nv = QVBoxLayout(note)
        nv.setContentsMargins(16, 14, 16, 14)
        nv.setSpacing(6)
        for line in ("The app reads your events. It cannot change or delete them.",
                     "The approval screen may say \"Google hasn't verified this "
                     "app\". Press Advanced, then Go to the app (unsafe).",
                     "The sign-in is saved on this computer only. You can sign "
                     "out here at any time."):
            item = QLabel("-   " + line)
            item.setWordWrap(True)
            nv.addWidget(item)
        lay.addWidget(note)

        self.status = QLabel("")
        self.status.setObjectName("Hint")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        lay.addStretch(1)

        row = QHBoxLayout()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.btn_sign = QPushButton("Sign in with Google")
        self.btn_sign.setObjectName("Primary")
        self.btn_sign.clicked.connect(self._start_sign_in)
        if not self._one_press():
            change = QPushButton("Use another key file...")
            change.clicked.connect(self._choose_file)
            row.addWidget(change)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.btn_sign)
        lay.addLayout(row)

    def _start_sign_in(self):
        self.btn_sign.setEnabled(False)
        self.btn_sign.setText("Waiting...")
        self.status.setText("Finish the approval in your browser. This window "
                            "changes when you are done.")

        def work():
            try:
                return ga.sign_in(), None
            except Exception as e:
                return None, e

        self._run(work, self._signed_in)

    def _signed_in(self, value, error):
        if error is not None:
            self._show_error(error, retry=self._retry_sign_in)
            return
        self._adding_page()

    def _retry_sign_in(self):
        self._signin_page()
        self._start_sign_in()

    # ---------- state 3: add the calendars by themselves ----------
    def _adding_page(self):
        """Google said yes: read the calendar list and add all of it."""
        page, lay = self._page()
        self._header(lay, "Adding your calendars",
                     "Google said yes. The app is reading your calendar list "
                     "now. This needs no more work from you.")
        self.status = QLabel("One moment...")
        self.status.setObjectName("Hint")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        lay.addStretch(1)
        row = QHBoxLayout()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(cancel)
        lay.addLayout(row)
        self._run(lambda: (ga.list_calendars(), None), self._add_all)

    def _add_all(self, value, error):
        if error is not None:
            self._show_error(error, retry=self._adding_page)
            return
        found = value or []
        if not found:
            self._header_page(
                "No calendars came back",
                "Google did not send a single calendar for this account. Sign "
                "in with the email that has your events, or make a calendar on "
                "calendar.google.com first.")
            return
        self.selected_calendars = [
            {"name": cal["name"], "type": "google", "value": cal["value"],
             "color": cal.get("color") or self.accent, "enabled": True}
            for cal in found]
        self.accept()

    # ---------- state 4: pick calendars on a later visit ----------
    def _calendars_page(self):
        page, lay = self._page()
        self._header(lay, "Your Google calendars",
                     "Tick the calendars you want on the wallpaper. You can "
                     "change this later in Settings.")

        self.status = QLabel("Loading your calendars...")
        self.status.setObjectName("Hint")
        lay.addWidget(self.status)
        self.lst = QListWidget()
        self.lst.setMinimumHeight(160)
        lay.addWidget(self.lst, 1)

        row = QHBoxLayout()
        out = QPushButton("Sign out")
        out.clicked.connect(self._sign_out)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.btn_add = QPushButton("Add selected")
        self.btn_add.setObjectName("Primary")
        self.btn_add.setEnabled(False)
        self.btn_add.clicked.connect(self._add_selected)
        row.addWidget(out)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.btn_add)
        lay.addLayout(row)

        self._run(lambda: (ga.list_calendars(), None), self._calendars_loaded)

    def _calendars_loaded(self, value, error):
        if error is not None:
            self._show_error(error, retry=self._calendars_page)
            return
        self.found = value or []
        self.lst.clear()
        if not self.found:
            self.status.setText("No calendars found on this account.")
            return
        for cal in self.found:
            item = QListWidgetItem(cal["name"])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setForeground(QColor(cal.get("color") or self.accent))
            item.setToolTip(cal["value"])
            self.lst.addItem(item)
        self.status.setText(f"{len(self.found)} calendar(s) on this account.")
        self.btn_add.setEnabled(True)

    def _add_selected(self):
        chosen = []
        for i in range(self.lst.count()):
            item = self.lst.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                cal = self.found[i]
                chosen.append({"name": cal["name"], "type": "google",
                               "value": cal["value"],
                               "color": cal.get("color") or self.accent,
                               "enabled": True})
        if not chosen:
            QMessageBox.information(self, "Google Calendar",
                                    "Tick at least one calendar.")
            return
        self.selected_calendars = chosen
        self.accept()

    def _sign_out(self):
        ga.sign_out()
        self._refresh()

    # ---------- error page ----------
    def _show_error(self, error, retry=None, headline=None, advice=None):
        """Say what went wrong in plain English, with a way to try again."""
        if headline is None:
            headline, advice = explain_error(error)
        page, lay = self._page()
        self._header(lay, headline, advice)
        detail = " ".join(str(error or "").split())
        if detail:
            if len(detail) > 200:
                detail = detail[:200].rstrip() + "..."
            lab = QLabel("What Google said: " + detail)
            lab.setObjectName("Hint")
            lab.setWordWrap(True)
            lay.addWidget(lab)
        lay.addStretch(1)
        row = QHBoxLayout()
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(close)
        if retry is not None:
            again = QPushButton("Try again")
            again.setObjectName("Primary")
            again.clicked.connect(retry)
            row.addWidget(again)
        lay.addLayout(row)

    def _header_page(self, title, text):
        """A short page with one Close button."""
        page, lay = self._page()
        self._header(lay, title, text)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addWidget(close)
        lay.addLayout(row)

    # ---------- helpers ----------
    def _run(self, fn, done):
        """Run fn in a thread and call done(value, error) on the UI thread."""
        box = {}

        def work():
            try:
                value, error = fn()
            except Exception as e:
                value, error = None, e
            box["value"] = value
            box["error"] = error

        threading.Thread(target=work, daemon=True).start()
        timer = QTimer(self)

        def check():
            if "value" in box or "error" in box:
                timer.stop()
                done(box.get("value"), box.get("error"))

        timer.timeout.connect(check)
        timer.start(350)
        self._timer = timer
