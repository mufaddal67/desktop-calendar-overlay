"""Settings window: a sidebar of pages, the options, and a live preview.

The preview on the right is the real calendar, drawn by the same code as the
desktop widget, on top of your own wallpaper, at the place it sits on screen.
"""
import datetime
import os
import sys

from PyQt6.QtCore import Qt, QDate, QPoint, QRect, QRectF, QSize, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QPainter, QPainterPath, QPixmap, QRegion,
                         QLinearGradient, QRadialGradient, QPen, QFont, QIcon)
from PyQt6.QtWidgets import (QApplication, QDialog, QVBoxLayout,
                             QHBoxLayout, QFormLayout, QGroupBox, QLabel,
                             QCheckBox, QComboBox, QLineEdit, QPushButton,
                             QListWidget, QListWidgetItem, QSpinBox,
                             QDoubleSpinBox, QSlider, QStackedWidget, QWidget,
                             QDateEdit, QColorDialog, QMessageBox, QFileDialog,
                             QFrame, QScrollArea, QInputDialog, QTimeEdit,
                             QGridLayout)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import load as load_config, save as save_config, calendar_source
from storage import dedupe_all, tasks_for
from ui.overlay import (DayDetailDialog, ScreenEyedropper, Overlay,
                        _swatch_icon, load_bundled_fonts)
from integrations.apple_calendar import list_calendars as apple_list_calendars
from ui.startup import (is_available as startup_available,
                        set_enabled as set_startup)
from ui.theme import (settings_qss, apply_dark_title_bar, DEFAULT_ACCENT,
                      ACCENT, ink_for, current as theme_current)
from ui.widgets import (Toggle, ColorChip, PresetTile, nav_icon, badge_pixmap,
                        app_icon_pixmap)
from ui.weather_icons import (STYLES as WEATHER_STYLES, DEFAULT_STYLE,
                              draw_weather_icon, normal_style)
from version import __version__

CAL_TYPES = [("iCal link or file (Google, Outlook, iCloud, .ics)", "ics"),
             ("Google Calendar (signed in)", "google")]

MAC = sys.platform == "darwin"
# The tray icon lives in the menu bar on macOS.
TRAY_WORD = "menu bar" if MAC else "tray"

LAYOUT_NAMES = {"corner": "Corner widget", "fullwall": "Full wallpaper",
                "tray": "Menu bar only" if MAC else "Tray only"}

WEBSITE_URL = "https://desktop-calendar-overlay-website.vercel.app/"

# Ready-made colour sets: glass panel (top and bottom), accent and text.
# Each keeps the text readable on its own panel.
COLOUR_PRESETS = (
    {"name": "Sand", "gradient_start": "#f3efe6", "gradient_end": "#e3dccb",
     "accent": "#c2703d", "text_color": "#1c1a16"},
    {"name": "Midnight", "gradient_start": "#1d2639", "gradient_end": "#0f1522",
     "accent": "#5b8cff", "text_color": "#e8edf7"},
    {"name": "Aurora", "gradient_start": "#12302e", "gradient_end": "#0b1f2a",
     "accent": "#3ecf8e", "text_color": "#e6fff4"},
    {"name": "Sunset", "gradient_start": "#3a1e2e", "gradient_end": "#21122a",
     "accent": "#ff8a5b", "text_color": "#fff0e8"},
    {"name": "Rose", "gradient_start": "#f8e9ee", "gradient_end": "#efd2dc",
     "accent": "#d6457a", "text_color": "#2a1620"},
    {"name": "Ocean", "gradient_start": "#e7f3f9", "gradient_end": "#cde3ee",
     "accent": "#1f7fb5", "text_color": "#0f2230"},
    {"name": "Lavender", "gradient_start": "#efebf9", "gradient_end": "#dcd4f0",
     "accent": "#7c5cff", "text_color": "#1d1733"},
    {"name": "Graphite", "gradient_start": "#2b2d33", "gradient_end": "#1a1c20",
     "accent": "#ff9f43", "text_color": "#f2f2f2"},
)

# Quick accent picks, next to the full colour picker.
ACCENT_PRESETS = ("#5b8cff", "#7c5cff", "#e255a1", "#ff6b6b", "#ff9f43",
                  "#f5c542", "#3ecf8e", "#2ec5d3")

# How each kind of calendar is named in the list.
CAL_KINDS = {"ics": "Link or file", "google": "Google", "apple": "iCloud",
             "outlook": "Outlook"}


def _text_color(bg):
    return ink_for(bg)


def _caps(text):
    """Put a capital on every word, for short labels in this window.

    Words with digits or symbols are left alone, so things like "24-hour",
    "#5b8cff" and ".ics" keep their look.
    """
    keep = {".ics", ".exe", ".zip", "iCal", "URL", "Google", "Windows",
            "macOS", "HH:MM", "iCloud"}
    out = []
    for word in str(text).split(" "):
        if not word:
            out.append(word)
            continue
        bare = word.strip(",:;!?()[]").rstrip(".")
        if bare in keep or bare.lower() in ("ics", "ical") or word.startswith("#"):
            out.append(word)
            continue
        letters = [i for i, ch in enumerate(word) if ch.isalpha()]
        if not letters:
            out.append(word)
            continue
        i = letters[0]
        word = word[:i] + word[i].upper() + word[i + 1:]
        out.append(word)
    return " ".join(out)


class ColorSwatch(QPushButton):
    """Colour button. Click opens the spectrum, right-click uses the dropper."""

    changed = pyqtSignal(str)

    def __init__(self, color="#ffffff", parent=None):
        super().__init__(parent)
        self.color = QColor(color).name() if QColor(color).isValid() else "#ffffff"
        self.setFixedSize(96, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click: colour spectrum. Right-click: pick from the screen.")
        self._paint()
        self.clicked.connect(self._pick)

    def _paint(self):
        self.setText(self.color.upper())
        self.setStyleSheet(
            f"QPushButton{{background:{self.color}; color:{_text_color(self.color)};"
            "border:1px solid rgba(0,0,0,0.18); border-radius:8px; padding:0;"
            "font-family:'Cascadia Mono','SF Mono',Consolas,monospace; font-size:11px;}"
            "QPushButton:hover{border:2px solid rgba(0,0,0,0.35);}"
            "QPushButton:disabled{color:rgba(0,0,0,0); border-color:rgba(0,0,0,0.08);}")

    def _set(self, color):
        if color and QColor(color).isValid():
            self.color = QColor(color).name()
            self._paint()

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Choose a colour")
        if c.isValid():
            self._set(c.name())
            self.changed.emit(self.color)

    def _from_screen(self):
        dlg = ScreenEyedropper(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.color:
            self._set(dlg.color.name())
            self.changed.emit(self.color)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self._from_screen()
            return
        super().mousePressEvent(event)


class CalendarPreview(QWidget):
    """The real calendar on your real wallpaper, scaled down.

    It uses the desktop widget's own drawing code, its size and its place on
    the screen, and reads its colours from the same wallpaper pixels, so what
    you see here is what appears on the desktop.
    """

    weather_ready = pyqtSignal(object)

    def __init__(self, parent=None, live=None):
        super().__init__(parent)
        self.cfg = {}
        # The calendar running on the desktop, if any. Its live state (the
        # clock, sync status, where it was dragged, the colours it read from
        # the screen) is copied so the preview shows exactly the same thing.
        self.live = live
        self._ov = Overlay(desktop_mode=False, preview=True)
        self._desk = None
        self._desk_key = None
        self._pal = None
        self._pal_key = None
        # Weather fetched here, for when no calendar is running to copy from.
        self._weather = None
        self._weather_requested = False
        self.weather_ready.connect(self._on_weather)
        self.setMinimumSize(300, 360)
        # Tick with the real clock, so the preview never shows a stale time.
        self._clock = QTimer(self)
        self._clock.timeout.connect(self.update)
        self._clock.start(15000)

    def set_config(self, cfg):
        self.cfg = dict(cfg)
        self.update()

    def fetch_weather(self, locate=False):
        """Fetch weather for the preview when no calendar is running."""
        self._weather_requested = True
        lat, lon = self.cfg.get("weather_lat"), self.cfg.get("weather_lon")

        def work():
            from integrations.weather import fetch
            result = fetch(lat, lon, locate)
            try:
                self.weather_ready.emit(result)
            except RuntimeError:
                pass    # Settings closed meanwhile

        import threading
        threading.Thread(target=work, daemon=True).start()

    def _on_weather(self, result):
        if isinstance(result[2], dict):
            self._weather = result[2]
        self.update()

    # ---- the desktop behind the widget ----
    def _screen(self):
        screens = QApplication.screens()
        idx = int(self.cfg.get("screen_index", 0) or 0)
        if 0 <= idx < len(screens):
            return screens[idx]
        return QApplication.primaryScreen()

    def _desktop(self, geo):
        """The wallpaper as it fills this screen, cached."""
        try:
            from ui.wallpaper import wallpaper_image, solid_background
            img, style = wallpaper_image()
        except Exception:
            img, style, solid_background = None, "", lambda: None
        key = (geo.width(), geo.height(), style, None if img is None else img.cacheKey())
        if self._desk is not None and self._desk_key == key:
            return self._desk
        w, h = max(1, geo.width()), max(1, geo.height())
        pm = QPixmap(w, h)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        solid = None if img is not None else solid_background()
        if img is not None:
            p.fillRect(0, 0, w, h, QColor("#000000"))
            iw, ih = img.width(), img.height()
            if style == "stretch":
                p.drawImage(QRectF(0, 0, w, h), img)
            elif style == "tile":
                for ty in range(0, h, ih):
                    for tx in range(0, w, iw):
                        p.drawImage(QPoint(tx, ty), img)
            elif style == "center":
                p.drawImage(QPoint((w - iw) // 2, (h - ih) // 2), img)
            else:
                cover = style not in ("fit",)
                s = max(w / iw, h / ih) if cover else min(w / iw, h / ih)
                dw, dh = iw * s, ih * s
                p.drawImage(QRectF((w - dw) / 2, (h - dh) / 2, dw, dh), img)
        elif solid:
            p.fillRect(0, 0, w, h, QColor(*solid))
        else:
            # No wallpaper file to read: a calm dark gradient stands in.
            g = QLinearGradient(0, 0, w, h)
            g.setColorAt(0.0, QColor("#1d2b3a"))
            g.setColorAt(1.0, QColor("#2f2035"))
            p.fillRect(0, 0, w, h, g)
            glow = QRadialGradient(w * 0.75, h * 0.2, max(w, h) * 0.6)
            glow.setColorAt(0.0, QColor(91, 140, 255, 70))
            glow.setColorAt(1.0, QColor(91, 140, 255, 0))
            p.fillRect(0, 0, w, h, glow)
        p.end()
        self._desk, self._desk_key = pm, key
        return pm

    def _live_matches(self):
        """True when the desktop calendar has the layout and view shown here."""
        ov = self.live
        if ov is None:
            return False
        try:
            return (ov.layout_mode == self.cfg.get("layout", "corner")
                    and ov.cfg.get("view", "month") == self.cfg.get("view", "month")
                    and int(ov.cfg.get("screen_index", 0) or 0)
                    == int(self.cfg.get("screen_index", 0) or 0))
        except RuntimeError:
            self.live = None
            return False

    def _widget_rect(self, geo, avail):
        """Where the calendar sits on the screen, like Overlay._apply_layout."""
        layout = self.cfg.get("layout", "corner")
        if layout == "fullwall":
            # The work area: the taskbar stays visible below it.
            return avail.translated(-geo.x(), -geo.y())
        w, h = (900, 560) if self.cfg.get("view", "month") == "week" else (500, 560)
        pos = self.cfg.get("window_pos")
        if (layout == "corner" and pos and self._live_matches()
                and self.live.isVisible()):
            # It may have been dragged since the settings were loaded.
            g = self.live.frameGeometry()
            pos = [g.x(), g.y()]
        if layout == "corner" and isinstance(pos, (list, tuple)) and len(pos) == 2:
            x, y = int(pos[0]) - geo.x(), int(pos[1]) - geo.y()
        else:
            x, y = avail.right() - 520 - geo.x(), avail.top() + 24 - geo.y()
        ax, ay = avail.x() - geo.x(), avail.y() - geo.y()
        x = max(ax, min(x, ax + avail.width() - w))
        y = max(ay, min(y, ay + avail.height() - h))
        return QRect(x, y, w, h)

    def _palette(self, screen, geo, rect):
        """The colours the desktop calendar picks at this spot.

        Uses the same reading as the desktop widget (wallpaper.analyze), not
        the stand-in picture drawn when no wallpaper file can be read, so both
        land on the same colours. When the desktop calendar sits right here,
        its own live reading wins.
        """
        glob = QRect(rect).translated(geo.topLeft())
        if self._live_matches():
            live = self.live.cfg
            if self.live.frameGeometry() == glob and live.get("_auto_ink"):
                return {"dark": live.get("_auto_dark"), "ink": live.get("_auto_ink"),
                        "accent": live.get("_auto_accent"), "tint": live.get("_auto_tint")}
        key = (glob.x(), glob.y(), glob.width(), glob.height(), self._desk_key)
        if self._pal_key != key:
            try:
                from ui.wallpaper import analyze
                self._pal = analyze(glob, screen)
            except Exception:
                self._pal = None
            self._pal_key = key
        return self._pal

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(area, 12, 12)
        p.setClipPath(clip)
        screen = self._screen()
        if screen is None or not self.cfg:
            p.fillRect(area, QColor("#1d2b3a"))
            p.end()
            return
        geo, avail = screen.geometry(), screen.availableGeometry()
        desk = self._desktop(geo)
        rect = self._widget_rect(geo, avail)
        layout = self.cfg.get("layout", "corner")

        # What part of the desktop to show: the whole screen for the full
        # wallpaper, otherwise the widget with a little desktop around it.
        if layout == "fullwall":
            src = QRectF(0, 0, geo.width(), geo.height())
        else:
            m = 46
            src = QRectF(rect).adjusted(-m, -m, m, m)
        scale = min(area.width() / src.width(), area.height() / src.height())
        src = QRectF(src.center().x() - area.width() / scale / 2,
                     src.center().y() - area.height() / scale / 2,
                     area.width() / scale, area.height() / scale)
        # Slide the view so it stays on the desktop where it can.
        dw, dh = desk.width(), desk.height()
        if src.width() <= dw:
            src.moveLeft(max(0.0, min(src.left(), dw - src.width())))
        if src.height() <= dh:
            src.moveTop(max(0.0, min(src.top(), dh - src.height())))
        p.fillRect(area, QColor("#16181d"))
        p.drawPixmap(area, desk, src)

        cfg = dict(self.cfg)
        pal = self._palette(screen, geo, rect)
        if pal:
            cfg.update({"_auto_dark": pal["dark"], "_auto_ink": pal["ink"],
                        "_auto_accent": pal["accent"], "_auto_tint": pal["tint"]})
        ov = self._ov
        ov.cfg = cfg
        ov.layout_mode = "fullwall" if layout == "fullwall" else "corner"
        ov._clock_offset = ov._clock_offset_for(ov.layout_mode, cfg.get("view", "month"))
        ov._weather_offset = ov._weather_offset_for(ov.layout_mode, cfg.get("view", "month"))
        ov.now = datetime.datetime.now()
        ov.sync_status = ""
        weather = self._weather
        if self.live is not None:
            try:
                weather = self.live.cfg.get("_weather") or weather
            except RuntimeError:
                self.live = None
        elif cfg.get("show_weather", True) and not self._weather_requested:
            self.fetch_weather()
        if isinstance(weather, dict):
            cfg["_weather"] = weather
        if self._live_matches():
            ov.sync_status = self.live.sync_status or ""
            # Same saved clock spots: use where the clock is right now.
            if self.live.cfg.get("clock_positions") == cfg.get("clock_positions"):
                ov._clock_offset = list(self.live._clock_offset)
            if self.live.cfg.get("weather_pos") == cfg.get("weather_pos"):
                ov._weather_offset = list(self.live._weather_offset)
        ov.resize(rect.width(), rect.height())
        ov._tasks = None
        ov.go_to_today()

        dpr = self.devicePixelRatioF()
        target = QRectF(area.x() + (rect.x() - src.x()) * scale,
                        area.y() + (rect.y() - src.y()) * scale,
                        rect.width() * scale, rect.height() * scale)
        # Draw at full size into a sharp buffer, then scale once.
        buf = QPixmap(max(1, int(target.width() * dpr * 2)),
                      max(1, int(target.height() * dpr * 2)))
        buf.fill(Qt.GlobalColor.transparent)
        bp = QPainter(buf)
        bp.scale(buf.width() / rect.width(), buf.height() / rect.height())
        ov.render(bp, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        bp.end()
        try:
            see = max(0.2, min(1.0, float(cfg.get("calendar_opacity", 1.0))))
        except (TypeError, ValueError):
            see = 1.0
        p.setOpacity(see)
        p.drawPixmap(target, buf, QRectF(buf.rect()))
        p.setOpacity(1.0)

        if layout == "tray":
            # Tray only: show where it opens from.
            p.setClipping(False)
            note = QRectF(area.x() + 10, area.bottom() - 34, area.width() - 20, 24)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 140))
            p.drawRoundedRect(note, 12, 12)
            p.setPen(QColor("#ffffff"))
            f = QFont(self.font())
            f.setPointSizeF(8.5)
            p.setFont(f)
            p.drawText(note, Qt.AlignmentFlag.AlignCenter,
                       f"Hidden until you click the {TRAY_WORD} icon")
        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.drawRoundedRect(area, 12, 12)
        p.end()


def _heading(text):
    lab = QLabel(text)
    lab.setObjectName("Hint")
    lab.setWordWrap(True)
    return lab


def _intro(text):
    lab = QLabel(text)
    lab.setObjectName("TabIntro")
    lab.setWordWrap(True)
    return lab


class SectionCard(QFrame):
    """A rounded card with its title inside, and a form for its rows."""

    def __init__(self, title, hint=""):
        super().__init__()
        self.setObjectName("Card")
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 18)
        v.setSpacing(12)
        head = QVBoxLayout()
        head.setSpacing(2)
        self._title = QLabel(title)
        self._title.setObjectName("CardTitle")
        head.addWidget(self._title)
        if hint:
            h = QLabel(hint)
            h.setObjectName("CardHint")
            h.setWordWrap(True)
            head.addWidget(h)
        v.addLayout(head)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        v.addLayout(form)
        self.form = form
        self.body = v

    def title(self):
        return self._title.text()

    def setTitle(self, text):
        self._title.setText(text)


def _section(title, hint=""):
    return SectionCard(title, hint)


def _color_row(color):
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    sw = ColorSwatch(color)
    lay.addWidget(sw)
    lay.addStretch(1)
    return row, sw


NAV_ICONS = ("appearance", "placement", "clock", "calendars", "days")

PAGES = (
    ("Appearance", "Opacity, colours, glass panel and text. The preview on the right "
                   "updates as you go."),
    ("Placement", "Where the calendar sits and how it behaves around other "
                  "windows."),
    ("Clock", "The clock above the month."),
    ("Calendars", "Every calendar you add is shown together. One event in two "
                  "calendars stays one event."),
    ("Days", "Open one day to plan it. Each day keeps its own list."),
)


GOOGLE_ICAL_PREFIX = "https://calendar.google.com/calendar/ical/"
GOOGLE_SETTINGS_URL = "https://calendar.google.com/calendar/r/settings"


class GoogleLinkDialog(QDialog):
    """Add a Google calendar by its secret iCal address, step by step."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Google Calendar")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(12)
        head = QLabel("ADD GOOGLE CALENDAR")
        head.setObjectName("DayTitle")
        v.addWidget(head)
        steps = QLabel(
            "<ol style='margin-left:-20px'>"
            "<li>Press <b>Open Google Calendar settings</b> below.</li>"
            "<li>On the left, under <b>Settings for my calendars</b>, click the "
            "calendar you want.</li>"
            "<li>Scroll to <b>Integrate calendar</b> and copy the "
            "<b>Secret address in iCal format</b>.</li></ol>"
            "Paste it here. Repeat for each calendar you want on the desktop.")
        steps.setWordWrap(True)
        steps.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(steps)
        opener = QPushButton("Open Google Calendar settings")
        opener.clicked.connect(self._open)
        row = QHBoxLayout()
        row.addWidget(opener)
        row.addStretch(1)
        v.addLayout(row)
        form = QFormLayout()
        self.ed_link = QLineEdit()
        self.ed_link.setPlaceholderText(GOOGLE_ICAL_PREFIX + "…/basic.ics")
        self.ed_link.textChanged.connect(self._check)
        self.ed_name = QLineEdit()
        self.ed_name.setPlaceholderText("Name, for example Personal")
        form.addRow("Secret address", self.ed_link)
        form.addRow("Name", self.ed_name)
        v.addLayout(form)
        self.msg = QLabel("")
        self.msg.setObjectName("Hint")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        note = QLabel("Keep this address private: anyone with it can see the "
                      "calendar. It stays on this computer.")
        note.setObjectName("Hint")
        note.setWordWrap(True)
        v.addWidget(note)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.btn_add = QPushButton("Add calendar")
        self.btn_add.setObjectName("Primary")
        self.btn_add.setEnabled(False)
        self.btn_add.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(self.btn_add)
        v.addLayout(btns)

    def _open(self):
        from ui.overlay import open_link
        open_link(GOOGLE_SETTINGS_URL)

    @staticmethod
    def clean(text):
        url = (text or "").strip().strip('"').strip()
        if url.lower().startswith("webcal://"):
            url = "https://" + url[9:]
        return url

    def _check(self):
        url = self.clean(self.ed_link.text())
        ok = url.startswith(GOOGLE_ICAL_PREFIX) and url.endswith(".ics")
        if not url:
            self.msg.setText("")
        elif not ok:
            self.msg.setText("That is not a Google iCal address. It starts with "
                             + GOOGLE_ICAL_PREFIX + " and ends with .ics.")
        elif "/public/" in url:
            self.msg.setText("This is the public address: it only works if the "
                             "calendar is public. The secret address is better.")
        else:
            self.msg.setText("Looks right.")
        self.btn_add.setEnabled(ok)

    def result_link(self):
        url = self.clean(self.ed_link.text())
        name = self.ed_name.text().strip()
        if not name:
            import urllib.parse
            try:
                cid = urllib.parse.unquote(url[len(GOOGLE_ICAL_PREFIX):].split("/")[0])
                name = cid if "@" in cid else "Google Calendar"
                if "group.calendar.google.com" in cid or "holiday" in cid:
                    name = "Google Calendar"
            except Exception:
                name = "Google Calendar"
        return url, name


class SettingsWindow(QDialog):
    def __init__(self, cfg=None, on_apply=None, on_sync=None, parent=None, live=None):
        super().__init__(parent)
        self.live = live
        self.cfg = dict(cfg or load_config())
        self.on_apply = on_apply
        self.on_sync = on_sync
        self.calendars = [dict(c) for c in self.cfg.get("calendars", [])]
        self._loading = False
        load_bundled_fonts()
        self.setWindowTitle("Desktop Calendar Settings")
        self.setMinimumSize(1060, 700)
        self.setModal(False)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinimizeButtonHint
                            | Qt.WindowType.WindowMaximizeButtonHint)
        self._restyle()

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- sidebar ----
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(212)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 14)
        sl.setSpacing(4)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo_pm = app_icon_pixmap(34)
        if logo_pm is not None:
            logo = QLabel()
            logo.setPixmap(logo_pm)
            logo.setFixedSize(34, 34)
            brand.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("DESKTOP CALENDAR")
        title.setObjectName("BrandTitle")
        ver = QLabel("Version " + __version__)
        ver.setObjectName("AppSubtitle")
        names.addWidget(title)
        names.addWidget(ver)
        brand.addLayout(names, 1)
        sl.addLayout(brand)
        sl.addSpacing(18)
        self.nav = QListWidget()
        self.nav.setObjectName("NavSidebar")
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setCursor(Qt.CursorShape.PointingHandCursor)
        from PyQt6.QtCore import QSize as _QSize
        self.nav.setIconSize(_QSize(18, 18))
        sl.addWidget(self.nav, 1)

        # Bottom of the sidebar: how many calendars, and two small links.
        sfoot = QFrame()
        sfoot.setObjectName("SidebarFoot")
        sfl = QVBoxLayout(sfoot)
        sfl.setContentsMargins(4, 12, 4, 0)
        sfl.setSpacing(2)
        self.lbl_side_status = QLabel("")
        self.lbl_side_status.setObjectName("SideMeta")
        self.lbl_side_status.setWordWrap(True)
        sfl.addWidget(self.lbl_side_status)
        sfl.addSpacing(4)
        whats = QPushButton("What's new in " + __version__)
        whats.setObjectName("Link")
        whats.setCursor(Qt.CursorShape.PointingHandCursor)
        whats.clicked.connect(self._whats_new)
        site = QPushButton("Website and help")
        site.setObjectName("Link")
        site.setCursor(Qt.CursorShape.PointingHandCursor)
        site.clicked.connect(self._open_website)
        sfl.addWidget(whats)
        sfl.addWidget(site)
        sl.addWidget(sfoot)
        root.addWidget(side)

        # ---- page column + preview column, footer under both ----
        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        cols = QHBoxLayout()
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(0)

        page_col = QVBoxLayout()
        page_col.setContentsMargins(28, 22, 22, 0)
        page_col.setSpacing(4)
        self.page_title = QLabel("")
        self.page_title.setObjectName("PageTitle")
        self.page_intro = _intro("")
        page_col.addWidget(self.page_title)
        page_col.addWidget(self.page_intro)
        page_col.addSpacing(4)
        self.stack = QStackedWidget()
        page_col.addWidget(self.stack, 1)
        cols.addLayout(page_col, 1)

        prev = QFrame()
        prev.setObjectName("PreviewPanel")
        prev.setFixedWidth(330)
        pl = QVBoxLayout(prev)
        pl.setContentsMargins(18, 22, 18, 16)
        pl.setSpacing(8)
        cap = QLabel("LIVE PREVIEW")
        cap.setObjectName("SectionTitle")
        pl.addWidget(cap)
        self.preview = CalendarPreview(live=live)
        pl.addWidget(self.preview, 1)
        self.preview_caption = QLabel("")
        self.preview_caption.setObjectName("PreviewCaption")
        self.preview_caption.setWordWrap(True)
        pl.addWidget(self.preview_caption)
        cols.addWidget(prev)
        main.addLayout(cols, 1)

        foot = QFrame()
        foot.setObjectName("Footer")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(20, 12, 20, 12)
        fl.setSpacing(8)
        self.lbl_state = QLabel("")
        self.lbl_state.setObjectName("StatusDot")
        self.lbl_state.setMinimumWidth(220)
        fl.addWidget(self.lbl_state)
        fl.addStretch(1)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_apply = QPushButton("Apply")
        self.btn_save = QPushButton("Save")
        self.btn_save.setObjectName("Primary")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._save)
        self.btn_apply.clicked.connect(self._apply)
        self.btn_cancel.clicked.connect(self.reject)
        for b in (self.btn_cancel, self.btn_apply, self.btn_save):
            b.setMinimumWidth(88)
            fl.addWidget(b)
        main.addWidget(foot)
        root.addLayout(main, 1)
        from PyQt6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence.StandardKey.Save, self, activated=self._save)

        self._add_page(self._colour_tab)
        self._add_page(self._layout_tab)
        self._add_page(self._clock_tab)
        self._add_page(self._calendar_sync_tab)
        self._add_page(self._days_tab)
        self.nav.currentRowChanged.connect(self.show_page)
        self._capitalise_labels()
        self.load_values()
        self._base = dict(self.cfg)
        self._wire_preview()
        # Both report on the main thread, after they have stored the result.
        self.preview.weather_ready.connect(self._weather_done)
        if self.live is not None:
            self.live.weather_ready.connect(self._weather_done)
        self.show_page(0)
        self._set_dirty(False)

    # ---------- look ----------
    def _restyle(self, dark=None):
        if dark is None:
            dark = bool(self.cfg.get("dark_mode", False))
        self.setStyleSheet(settings_qss(self.cfg.get("accent", DEFAULT_ACCENT), dark=dark))
        # Painted switches and icons use this window's own colours.
        self.theme_colors = dict(theme_current())
        apply_dark_title_bar(self, dark)
        nav = getattr(self, "nav", None)
        if nav is not None:
            t = self.theme_colors
            for i in range(nav.count()):
                nav.item(i).setIcon(nav_icon(NAV_ICONS[i], t["muted"], t["accent"]))
        for w in self.findChildren(Toggle) + self.findChildren(ColorChip):
            w.update()
        if hasattr(self, "cb_weather_style"):
            self._style_icons(dark)

    # ---------- pages ----------
    def _add_page(self, builder):
        """Put one page in a scroll area and add its entry to the sidebar."""
        title = PAGES[self.stack.count()][0]
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = builder()
        inner.layout().setContentsMargins(0, 0, 8, 16)
        area.setWidget(inner)
        self.stack.addWidget(area)
        item = QListWidgetItem(title)
        item.setTextAlignment(Qt.AlignmentFlag.AlignLeft |
                              Qt.AlignmentFlag.AlignVCenter)
        t = getattr(self, "theme_colors", None) or theme_current()
        item.setIcon(nav_icon(NAV_ICONS[self.stack.count() - 1],
                              t["muted"], t["accent"]))
        self.nav.addItem(item)

    def _capitalise_labels(self):
        """Capitals for section titles, field labels and buttons."""
        for box in self.findChildren(SectionCard):
            box.setTitle(_caps(box.title()))
            form = box.form
            for row in range(form.rowCount()):
                item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                if item and item.widget() and isinstance(item.widget(), QLabel):
                    label = item.widget()
                    label.setText(_caps(label.text()))
        for button in self.findChildren(QPushButton):
            if (isinstance(button, ColorSwatch) or not button.text()
                    or button.objectName() == "Link"):
                continue
            button.setText(_caps(button.text()))

    def show_page(self, index):
        index = max(0, min(int(index), self.stack.count() - 1))
        self.stack.setCurrentIndex(index)
        if self.nav.currentRow() != index:
            self.nav.setCurrentRow(index)
        self.page_title.setText(PAGES[index][0].upper())
        self.page_intro.setText(PAGES[index][1])

    # ---------- pages ----------
    def _page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(14)
        return page, v

    def _colour_tab(self):
        page, v = self._page()

        see = _section("Opacity",
                       "How solid the whole calendar is. Slide left to let "
                       "more of your wallpaper show through it.")
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(12)
        lo = QLabel("See-through")
        lo.setObjectName("FieldHint")
        hi = QLabel("Solid")
        hi.setObjectName("FieldHint")
        self.sl_see = QSlider(Qt.Orientation.Horizontal)
        self.sl_see.setRange(20, 100)
        self.sl_see.setPageStep(10)
        self.lbl_see = QLabel("100%")
        self.lbl_see.setObjectName("CardTitle")
        self.lbl_see.setFixedWidth(48)
        self.lbl_see.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.sl_see.valueChanged.connect(lambda n: self.lbl_see.setText(f"{n}%"))
        rl.addWidget(lo)
        rl.addWidget(self.sl_see, 1)
        rl.addWidget(hi)
        rl.addWidget(self.lbl_see)
        see.body.addWidget(row)
        v.addWidget(see)

        presets = _section("Colour presets",
                           "One click sets the glass panel, accent and text "
                           "colours. You can still fine-tune each one below.")
        grid_w = QWidget()
        grid = QGridLayout(grid_w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.preset_tiles = []
        for i, preset in enumerate(COLOUR_PRESETS):
            tile = PresetTile(preset)
            tile.picked.connect(self._apply_preset)
            grid.addWidget(tile, i // 4, i % 4)
            self.preset_tiles.append(tile)
        grid.setColumnStretch(4, 1)
        presets.body.addWidget(grid_w)
        v.addWidget(presets)

        match = _section("Wallpaper matching")
        self.cb_auto_accent = Toggle("Pick colours that stand out against my wallpaper")
        self.cb_auto_accent.setToolTip(
            "Reads the wallpaper behind the calendar and uses its opposite "
            "colour for today, the date line and the outline of every day.")
        match.form.addRow(self.cb_auto_accent)
        self.cb_auto_text = Toggle("Light text on dark wallpapers, dark text on light ones")
        match.form.addRow(self.cb_auto_text)
        self.cb_vibrant = Toggle("Make it bold: yellow on dark wallpapers, "
                                 "burgundy on light ones")
        self.cb_vibrant.setToolTip(
            "Plain white or black text can vanish into a wallpaper. A bold "
            "colour that wallpapers rarely use keeps the calendar easy to spot.")
        match.form.addRow(self.cb_vibrant)
        self.cb_auto_text.toggled.connect(self.cb_vibrant.setEnabled)
        match.form.addRow(_heading("The calendar looks at the wallpaper again "
                                   "every few minutes, so a new wallpaper is "
                                   "picked up by itself."))
        v.addWidget(match)

        panel = _section("Glass panel")
        self.cb_panel = Toggle("Show a glass panel behind the calendar")
        self.cb_panel.toggled.connect(self._panel_state)
        panel.form.addRow(self.cb_panel)
        row, self.sl_opacity, self.lbl_opacity = self._strength_row()
        panel.form.addRow("Strength", row)
        self.cb_auto_panel = Toggle("Tint the panel from the wallpaper")
        self.cb_auto_panel.toggled.connect(self._panel_state)
        panel.form.addRow(self.cb_auto_panel)
        row, self.sw_start = _color_row(self.cfg.get("gradient_start", "#f3efe6"))
        panel.form.addRow("Top colour", row)
        row, self.sw_end = _color_row(self.cfg.get("gradient_end", "#e3dccb"))
        panel.form.addRow("Bottom colour", row)
        v.addWidget(panel)

        colours = _section("Colours")
        row, self.sw_accent = _color_row(self.cfg.get("accent", DEFAULT_ACCENT))
        colours.form.addRow("Accent", row)
        self.sw_accent.changed.connect(self._accent_picked)
        chips = QWidget()
        chl = QHBoxLayout(chips)
        chl.setContentsMargins(0, 0, 0, 0)
        chl.setSpacing(4)
        self.accent_chips = []
        for colour in ACCENT_PRESETS:
            chip = ColorChip(colour)
            chip.picked.connect(self._accent_preset)
            chl.addWidget(chip)
            self.accent_chips.append(chip)
        chl.addStretch(1)
        self.sw_accent.changed.connect(self._mark_chip)
        colours.form.addRow("", chips)
        row, self.sw_text = _color_row(self.cfg.get("text_color", "#14161b"))
        colours.form.addRow("Text", row)
        self.sw_text.changed.connect(self._text_picked)
        self.ed_palette = QLineEdit(", ".join(self.cfg.get("task_colors", [])))
        self.ed_palette.setPlaceholderText("#5b8cff, #ff6b6b, #3ecf8e")
        colours.form.addRow("Task colours", self.ed_palette)
        colours.form.addRow("", _heading("Picking an accent or text colour turns "
                                         "the matching option above off."))
        v.addWidget(colours)

        text = _section("Text")
        self.cb_font = QComboBox()
        for f in self.cfg.get("fonts", ["System"]):
            label = {"System": "System default",
                     "Limelight": "Limelight (as on the website)"}.get(f, f)
            self.cb_font.addItem(label, f)
        text.form.addRow("Font", self.cb_font)
        self.spin_scale = QDoubleSpinBox()
        self.spin_scale.setRange(0.6, 2.0)
        self.spin_scale.setSingleStep(0.05)
        self.spin_scale.setDecimals(2)
        self.spin_scale.setSuffix(" ×")
        self.spin_scale.setMaximumWidth(140)
        text.form.addRow("Size", self.spin_scale)
        self.cb_small_text = QComboBox()
        for label, value in (("Normal", 1.0), ("Larger", 1.2), ("Largest", 1.4)):
            self.cb_small_text.addItem(label, value)
        self.cb_small_text.setToolTip(
            "Day names, day numbers, events and the sync line. Larger reads "
            "better on small or high-resolution monitors.")
        self.cb_small_text.setMaximumWidth(140)
        text.form.addRow("Small text", self.cb_small_text)
        self.cb_bold_days = Toggle("Bold text, so everything is easy to read")
        text.form.addRow(self.cb_bold_days)
        v.addWidget(text)

        bg = _section("Background image",
                      "Show the calendar over your own picture instead of the "
                      "desktop wallpaper. The picture is scaled to fill the "
                      "window, with no black bars.")
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        self.ed_bg = QLineEdit()
        self.ed_bg.setReadOnly(True)
        self.ed_bg.setPlaceholderText("No image chosen")
        rl.addWidget(self.ed_bg, 1)
        btn_browse = QPushButton("Choose...")
        btn_browse.clicked.connect(self._choose_bg)
        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self._clear_bg)
        rl.addWidget(btn_browse)
        rl.addWidget(btn_clear)
        bg.form.addRow("Image", row)
        v.addWidget(bg)

        win = _section("This window")
        self.cb_dark_mode = Toggle("Dark mode")
        self.cb_dark_mode.toggled.connect(lambda on: self._restyle(on))
        win.form.addRow(self.cb_dark_mode)
        v.addWidget(win)
        v.addStretch(1)
        return page

    def _layout_tab(self):
        page, v = self._page()
        place = _section("Placement")
        self.cb_layout = QComboBox()
        self.cb_layout.addItem("Corner widget: a card on the desktop", "corner")
        self.cb_layout.addItem("Full wallpaper: across the whole screen", "fullwall")
        self.cb_layout.addItem(f"{LAYOUT_NAMES['tray']}: opens from the "
                               f"{TRAY_WORD} icon", "tray")
        place.form.addRow("Layout", self.cb_layout)
        self.cb_view = QComboBox()
        self.cb_view.addItem("Month", "month")
        self.cb_view.addItem("Week", "week")
        place.form.addRow("View", self.cb_view)
        self.cb_week_start = QComboBox()
        self.cb_week_start.addItem("Monday", "monday")
        self.cb_week_start.addItem("Sunday", "sunday")
        place.form.addRow("Week starts on", self.cb_week_start)
        self.cb_screen = QComboBox()
        for i, s in enumerate(QApplication.screens()):
            self.cb_screen.addItem(
                f"Screen {i + 1}: {s.name()} ({s.size().width()}×{s.size().height()})", i)
        place.form.addRow("Screen", self.cb_screen)
        v.addWidget(place)

        behave = _section("Behaviour")
        self.cb_desktop_only = Toggle("Keep it on the desktop, behind other apps")
        self.cb_icons_on_top = Toggle("Keep the desktop icons in front of it (full wallpaper)")
        self.cb_icons_on_top.setToolTip(
            "Full wallpaper only. The icons stay on top of the calendar.")
        self.cb_edge_snap = Toggle("Snap to the screen edges when I drag it")
        self.cb_fade_in = Toggle("Fade in when it appears")
        self.cb_startup = Toggle("Open when I sign in")
        if not startup_available():
            self.cb_startup.setEnabled(False)
            self.cb_startup.setText("Open when I sign in (not available here)")
        for cb in (self.cb_desktop_only, self.cb_icons_on_top, self.cb_edge_snap,
                   self.cb_fade_in, self.cb_startup):
            if cb is self.cb_icons_on_top and MAC:
                # macOS: the calendar always sits just above the desktop
                # icons; there is no layer under them to move it to.
                cb.hide()
                continue
            behave.form.addRow(cb)
        v.addWidget(behave)

        pos = _section("Position")
        reset = QPushButton("Move it back to the corner")
        reset.clicked.connect(self._reset_layout)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(reset)
        rl.addStretch(1)
        pos.form.addRow(row)
        pos.form.addRow(_heading("Drag the widget to move it, and drag the "
                                 "clock to move the clock."))
        v.addWidget(pos)
        v.addStretch(1)
        return page

    def _clock_tab(self):
        page, v = self._page()
        clock = _section("Clock")
        self.cb_show_clock = Toggle("Show the clock and date")
        self.cb_clock_24h = Toggle("24-hour time")
        self.cb_clock_drag = Toggle("Let me drag the clock to a new spot")
        for cb in (self.cb_show_clock, self.cb_clock_24h, self.cb_clock_drag):
            clock.form.addRow(cb)
        reset = QPushButton("Put the clock, month title and weather back")
        reset.clicked.connect(self._reset_clock)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(reset)
        rl.addStretch(1)
        clock.form.addRow(row)
        v.addWidget(clock)

        upcoming = _section("Coming up")
        self.cb_next_up = Toggle("Show what is next today at the bottom of the calendar")
        upcoming.form.addRow(self.cb_next_up)
        self.spin_remind = QSpinBox()
        self.spin_remind.setRange(0, 120)
        self.spin_remind.setSuffix(" min before")
        self.spin_remind.setSpecialValueText("Off")
        upcoming.form.addRow("Remind me", self.spin_remind)
        self.spin_remind.setMaximumWidth(200)
        self.spin_headsup = QSpinBox()
        self.spin_headsup.setRange(0, 180)
        self.spin_headsup.setSingleStep(15)
        self.spin_headsup.setSuffix(" min before")
        self.spin_headsup.setSpecialValueText("Off")
        upcoming.form.addRow("Early heads-up", self.spin_headsup)
        self.spin_headsup.setMaximumWidth(200)
        self.cb_evening = Toggle("")
        self.cb_evening.setToolTip("Evening note about tomorrow")
        self.time_evening = QTimeEdit()
        self.time_evening.setDisplayFormat("HH:mm")
        self.time_evening.setFixedWidth(96)
        self.cb_evening.toggled.connect(self.time_evening.setEnabled)
        ev_row = QWidget()
        evl = QHBoxLayout(ev_row)
        evl.setContentsMargins(0, 0, 0, 0)
        evl.setSpacing(12)
        ev_lab = QLabel("Evening note about tomorrow at")
        ev_lab.setObjectName("RowLabel")
        evl.addWidget(ev_lab, 1)
        evl.addWidget(self.time_evening)
        evl.addWidget(self.cb_evening)
        upcoming.form.addRow(ev_row)
        upcoming.form.addRow(_heading("Reminders appear as a small notice from the "
                                      f"{TRAY_WORD} icon, never a window. Online meetings "
                                      "get a Join Now button on the calendar 10 "
                                      "minutes before they start."))
        v.addWidget(upcoming)

        months = _section("Moving around")
        months.body.setSpacing(6)
        months.form.addRow(_heading("Use the round arrows next to the month, or "
                                    "the arrow keys. Today, or the T key, jumps "
                                    "back to the current month."))
        v.addWidget(months)

        weather = _section("Weather",
                           "The temperature and conditions where the computer "
                           "is. In edit mode you can drag it, resize it or "
                           "close it.")
        self.cb_show_weather = Toggle("Show the weather")
        weather.form.addRow(self.cb_show_weather)
        self.cb_weather_style = QComboBox()
        for value, name in WEATHER_STYLES:
            self.cb_weather_style.addItem(name, value)
        self._style_icons(bool(self.cfg.get("dark_mode", False)))
        weather.form.addRow("Style", self.cb_weather_style)
        self.btn_weather_refresh = QPushButton("Refresh location and weather")
        self.btn_weather_refresh.clicked.connect(self._refresh_weather_now)
        weather.form.addRow(self.btn_weather_refresh)
        v.addWidget(weather)
        v.addStretch(1)
        return page

    def _provider_tile(self, badge, fill, name, text, button, extra=None):
        """One way to add calendars: a badge, a line of text, a button."""
        tile = QFrame()
        tile.setObjectName("Tile")
        v = QVBoxLayout(tile)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(10)
        b = QLabel()
        b.setPixmap(badge_pixmap(badge, fill, 32))
        b.setFixedSize(32, 32)
        top.addWidget(b)
        title = QLabel(name)
        title.setObjectName("TileTitle")
        top.addWidget(title, 1)
        pill = QLabel("Connected")
        pill.setObjectName("Pill")
        pill.hide()
        top.addWidget(pill, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)
        if isinstance(text, QLabel):
            lab = text
        else:
            lab = QLabel(text)
        lab.setObjectName("TileText")
        lab.setWordWrap(True)
        lab.setMinimumHeight(34)
        lab.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        v.addWidget(lab, 1)
        row = QHBoxLayout()
        row.setSpacing(10)
        button.setObjectName(button.objectName() or "Small")
        row.addWidget(button)
        if extra is not None:
            extra.setObjectName("Link")
            extra.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(extra)
        row.addStretch(1)
        v.addLayout(row)
        tile.pill = pill
        return tile

    def _calendar_sync_tab(self):
        page, v = self._page()

        # ---- ways to add calendars, as four tiles ----
        add_ways = _section("Connect a calendar",
                            "Pick where your events live. You can add as many "
                            "calendars as you like.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        # Google by its private iCal link: no sign-in, no "unverified app"
        # warning from Google, works for any Google account. Signing in is
        # kept as the second, advanced way.
        self.btn_google_link = QPushButton("Add with link...")
        self.btn_google_link.setObjectName("Primary")
        self.btn_google_link.clicked.connect(self._google_link)
        self.btn_google = QPushButton("Sign in instead")
        self.btn_google.clicked.connect(self._google_login)
        self.lbl_google = QLabel("")
        self.tile_google = self._provider_tile(
            "G", "#4285f4", "Google Calendar",
            "Paste your calendar's secret iCal address. No sign-in needed.",
            self.btn_google_link, self.btn_google)

        self.btn_apple = QPushButton("Sign in...")
        self.btn_apple.clicked.connect(self._apple_login)
        self.tile_apple = self._provider_tile(
            "iC", "#6e6e73", "Apple iCloud",
            "Sign in with your Apple ID and an app-specific password.",
            self.btn_apple)

        self.btn_outlook = QPushButton("Sign in...")
        self.btn_outlook.clicked.connect(self._outlook_login)
        self.lbl_outlook = QLabel("")
        self.tile_outlook = self._provider_tile(
            "O", "#0f6cbd", "Outlook", self.lbl_outlook, self.btn_outlook)

        btn_other = QPushButton("Add link or file...")
        btn_other.clicked.connect(self._focus_add_form)
        self.tile_other = self._provider_tile(
            ".ics", "#7c5cff", "Any other calendar",
            "Any iCal (.ics) link or file: work, school, sports, holidays.",
            btn_other)
        grid.addWidget(self.tile_google, 0, 0)
        grid.addWidget(self.tile_apple, 0, 1)
        grid.addWidget(self.tile_outlook, 1, 0)
        grid.addWidget(self.tile_other, 1, 1)
        add_ways.body.addLayout(grid)
        v.addWidget(add_ways)

        # ---- the calendars you have ----
        mine = _section("Your calendars",
                        "Untick a calendar to hide it without removing it.")
        self.lst_cal = QListWidget()
        self.lst_cal.setMinimumHeight(150)
        self.lst_cal.itemChanged.connect(self._cal_checked)
        self.lbl_no_cals = QLabel("No calendars yet. Connect one above and its "
                                  "events appear on the desktop.")
        self.lbl_no_cals.setObjectName("Empty")
        self.lbl_no_cals.setWordWrap(True)
        self.lbl_no_cals.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mine.body.addWidget(self.lst_cal, 1)
        mine.body.addWidget(self.lbl_no_cals)

        row = QHBoxLayout()
        row.setSpacing(8)
        syn = QPushButton("Sync now")
        syn.clicked.connect(self._sync_now)
        rm = QPushButton("Remove selected")
        rm.setObjectName("Danger")
        rm.clicked.connect(self._remove_cal)
        clean = QPushButton("Remove duplicates")
        clean.setObjectName("Ghost")
        clean.setToolTip("Tasks you added twice on the same day are merged.")
        clean.clicked.connect(self._clean_now)
        row.addWidget(syn)
        row.addWidget(rm)
        row.addStretch(1)
        row.addWidget(clean)
        mine.body.addLayout(row)
        v.addWidget(mine)

        add = _section("Add a link or file",
                       "Paste an iCal address (https:// or webcal://) or "
                       "choose a saved .ics file.")
        self.card_add = add
        self.ed_cal_name = QLineEdit()
        self.ed_cal_name.setPlaceholderText("Name, for example Work")
        self.cb_cal_type = QComboBox()
        for label, key in CAL_TYPES:
            self.cb_cal_type.addItem(label, key)
        self.cb_cal_type.currentIndexChanged.connect(self._type_changed)
        self.ed_cal_value = QLineEdit()
        self.ed_cal_value.setPlaceholderText("Calendar ID (usually primary)")
        self.sw_cal = ColorSwatch(ACCENT)
        choose = QPushButton("File...")
        choose.clicked.connect(self._choose_ics)
        value_row = QWidget()
        vl = QHBoxLayout(value_row)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.addWidget(self.ed_cal_value, 1)
        vl.addWidget(choose)
        add.form.addRow("Name", self.ed_cal_name)
        add.form.addRow("Type", self.cb_cal_type)
        add.form.addRow("Address", value_row)
        color_row = QWidget()
        cl = QHBoxLayout(color_row)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.sw_cal)
        cl.addStretch(1)
        add.form.addRow("Colour", color_row)
        btn_add = QPushButton("Add calendar")
        btn_add.setObjectName("Primary")
        btn_add.setMaximumWidth(190)
        btn_add.clicked.connect(self._add_cal)
        add.form.addRow("", btn_add)
        add.form.addRow("", _heading("Shared iCloud calendar without signing in: on "
                                     "iCloud.com open Calendar, share a calendar, "
                                     "turn on Public Calendar and paste the link."))
        v.addWidget(add)

        sync = _section("Sync")
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 720)
        self.spin_interval.setSuffix(" minutes")
        self.spin_interval.setMaximumWidth(140)
        sync.form.addRow("Check for new events every", self.spin_interval)
        self.cb_dedupe = Toggle("Remove duplicate events from many calendars")
        sync.form.addRow(self.cb_dedupe)
        v.addWidget(sync)

        self._reload_cals()
        self._type_changed()
        return page

    def _days_tab(self):
        page, v = self._page()
        day = _section("Open a day")
        self.ed_date = QDateEdit(QDate.currentDate())
        self.ed_date.setCalendarPopup(True)
        self.ed_date.setDisplayFormat("dddd, d MMMM yyyy")
        day.form.addRow("Day", self.ed_date)
        btn = QPushButton("Open this day")
        btn.setObjectName("Primary")
        btn.clicked.connect(self._open_day)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(btn)
        rl.addStretch(1)
        day.form.addRow(row)
        day.form.addRow(_heading("You can also click any day on the calendar."))
        v.addWidget(day)

        info = _section("In the day window")
        for line in ("Add: type a title and a time like 09:30, pick a colour, press Add.",
                     "Change: select a task, edit it, press Update selected.",
                     "Finish: tick the box next to a task.",
                     "Everything saves as you go. Press Done to close."):
            lab = QLabel(line)
            lab.setWordWrap(True)
            info.form.addRow(lab)
        v.addWidget(info)
        n = len(tasks_for(QDate.currentDate().toString("yyyy-MM-dd")))
        count = QLabel(f"Tasks today: {n}")
        count.setObjectName("Hint")
        v.addWidget(count)
        v.addStretch(1)
        return page

    # ---------- small helpers ----------
    def _strength_row(self):
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setMinimumWidth(160)
        val = QLabel("0%")
        val.setObjectName("FieldHint")
        val.setFixedWidth(42)
        slider.valueChanged.connect(lambda n: val.setText(f"{n}%"))
        lay.addWidget(slider, 1)
        lay.addWidget(val)
        return row, slider, val

    def _text_picked(self, color):
        if self.cb_auto_text.isChecked():
            self.cb_auto_text.setChecked(False)

    def _accent_picked(self, color):
        if self.cb_auto_accent.isChecked():
            self.cb_auto_accent.setChecked(False)

    def _panel_state(self):
        on = self.cb_panel.isChecked()
        if on and self.sl_opacity.value() == 0 and not self._loading:
            self.sl_opacity.setValue(38)
        custom = on and not self.cb_auto_panel.isChecked()
        self.sl_opacity.setEnabled(on)
        self.lbl_opacity.setEnabled(on)
        self.cb_auto_panel.setEnabled(on)
        self.sw_start.setEnabled(custom)
        self.sw_end.setEnabled(custom)

    # ---------- live preview ----------
    def _wire_preview(self):
        """Every control updates the preview and marks the window unsaved."""
        for w in self.findChildren(QCheckBox):
            w.toggled.connect(self._changed)
        for w in self.findChildren(QComboBox):
            w.currentIndexChanged.connect(self._changed)
        for w in self.findChildren(QSlider):
            w.valueChanged.connect(self._changed)
        for w in self.findChildren(QSpinBox) + self.findChildren(QDoubleSpinBox):
            w.valueChanged.connect(self._changed)
        for w in self.findChildren(QTimeEdit):
            w.timeChanged.connect(self._changed)
        for w in self.findChildren(ColorSwatch):
            w.changed.connect(self._changed)
        self.ed_palette.textChanged.connect(self._changed)

    def _changed(self, *args):
        if self._loading:
            return
        self._mark_preset()
        self._set_dirty(True)
        self._update_preview()

    def _set_dirty(self, dirty):
        self._dirty = dirty
        self.btn_apply.setEnabled(dirty)
        self.lbl_state.setText("Unsaved changes" if dirty else "")

    def _update_preview(self):
        try:
            c = self.collect()
        except Exception:
            return
        self.preview.set_config(c)
        bits = [LAYOUT_NAMES.get(c.get("layout"), "Corner widget"),
                "week" if c.get("view") == "week" else "month"]
        if c.get("gradient_enabled") and c.get("opacity", 0) > 0.01:
            bits.append(f"{int(round(c['opacity'] * 100))}% glass")
        else:
            bits.append("no panel")
        see = c.get("calendar_opacity", 1.0)
        if see < 0.995:
            bits.append(f"{int(round(see * 100))}% opacity")
        if c.get("auto_accent", True):
            bits.append("colours from your wallpaper")
        self.preview_caption.setText(" · ".join(bits).capitalize())

    # ---------- load current values ----------
    def _choose_bg(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a background image", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            self.ed_bg.setText(path)
            self._changed()

    def _clear_bg(self):
        self.ed_bg.setText("")
        self._changed()

    def _refresh_weather_now(self):
        if not self.cb_show_weather.isChecked():
            self.lbl_state.setText("Turn on Show the weather first")
            return
        if self.live is not None:
            try:
                if (not self.live._weather_busy
                        and not self.live._refresh_weather(locate=True)):
                    # Switched on here, but not saved yet.
                    self.lbl_state.setText("Press Apply first")
                    return
            except RuntimeError:
                self.live = None
        if self.live is None:
            self.preview.fetch_weather(locate=True)
        self.lbl_state.setText("Refreshing...")

    def _weather_done(self, result):
        """A fetch finished: say how it went, if the button asked for it."""
        self.preview.update()
        if self.lbl_state.text() == "Refreshing...":
            self.lbl_state.setText("Weather updated" if isinstance(result[2], dict)
                                   else "Could not reach the weather service")

    def _style_icons(self, dark=False):
        """Show each weather style as a small picture in its menu."""
        ink = QColor("#f5f7fb" if dark else "#14161b")
        self.cb_weather_style.setIconSize(QSize(22, 22))
        for i in range(self.cb_weather_style.count()):
            pm = QPixmap(66, 66)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            draw_weather_icon(p, QRectF(0, 0, 66, 66), "partly",
                              self.cb_weather_style.itemData(i), ink, dark=dark)
            p.end()
            self.cb_weather_style.setItemIcon(i, QIcon(pm))

    def load_values(self):
        self._loading = True
        try:
            c = self.cfg
            self.cb_show_clock.setChecked(bool(c.get("show_clock", True)))
            self.cb_clock_24h.setChecked(bool(c.get("clock_24h", True)))
            self.cb_show_weather.setChecked(bool(c.get("show_weather", True)))
            idx = self.cb_weather_style.findData(
                normal_style(c.get("weather_style")))
            self.cb_weather_style.setCurrentIndex(max(0, idx))
            self.cb_next_up.setChecked(bool(c.get("show_next_up", True)))
            self.spin_remind.setValue(int(c.get("remind_minutes", 5) or 0))
            self.spin_headsup.setValue(int(c.get("headsup_minutes", 30) or 0))
            self.cb_evening.setChecked(bool(c.get("evening_nudge", True)))
            self.time_evening.setEnabled(self.cb_evening.isChecked())
            from PyQt6.QtCore import QTime
            tm = QTime.fromString(str(c.get("evening_time") or "20:00"), "HH:mm")
            self.time_evening.setTime(tm if tm.isValid() else QTime(20, 0))
            self.cb_clock_drag.setChecked(bool(c.get("clock_draggable", True)))
            self.spin_interval.setValue(int(c.get("sync_interval_minutes", 5)))
            self.cb_dedupe.setChecked(bool(c.get("dedupe_sync", True)))
            self.cb_layout.setCurrentIndex(max(0, self.cb_layout.findData(c.get("layout", "corner"))))
            self.sl_opacity.setValue(int(round(float(c.get("opacity", 0.0)) * 100)))
            try:
                see = float(c.get("calendar_opacity", 1.0))
            except (TypeError, ValueError):
                see = 1.0
            self.sl_see.setValue(max(20, min(100, int(round(see * 100)))))
            self.cb_edge_snap.setChecked(bool(c.get("edge_snap", True)))
            self.cb_fade_in.setChecked(bool(c.get("fade_in", True)))
            self.cb_desktop_only.setChecked(bool(c.get("desktop_only", True)))
            self.cb_icons_on_top.setChecked(bool(c.get("keep_icons_on_top", False)))
            self.cb_view.setCurrentIndex(max(0, self.cb_view.findData(c.get("view", "month"))))
            self.cb_week_start.setCurrentIndex(
                max(0, self.cb_week_start.findData(c.get("week_start", "monday"))))
            if self.cb_startup.isEnabled():
                self.cb_startup.setChecked(bool(c.get("start_with_windows", False)))
            self.cb_dark_mode.setChecked(bool(c.get("dark_mode", False)))
            f = c.get("font_family", "Limelight")
            if self.cb_font.findData(f) < 0:
                self.cb_font.addItem(f, f)
            self.cb_font.setCurrentIndex(self.cb_font.findData(f))
            self.spin_scale.setValue(float(c.get("font_scale", 1.0)))
            boost = float(c.get("small_text_boost", 1.2) or 1.2)
            i = min(range(self.cb_small_text.count()),
                    key=lambda k: abs(self.cb_small_text.itemData(k) - boost))
            self.cb_small_text.setCurrentIndex(i)
            self.cb_bold_days.setChecked(bool(c.get("bold_days", True)))
            self.cb_screen.setCurrentIndex(min(int(c.get("screen_index", 0)),
                                               max(0, self.cb_screen.count() - 1)))
            self.cb_panel.setChecked(bool(c.get("gradient_enabled", True)))
            self.cb_auto_panel.setChecked(bool(c.get("auto_panel", True)))
            self.sw_start._set(c.get("gradient_start", "#f3efe6"))
            self.sw_end._set(c.get("gradient_end", "#e3dccb"))
            self.sw_text._set(c.get("text_color", "#14161b"))
            self.cb_auto_text.setChecked(bool(c.get("auto_text", True)))
            self.cb_vibrant.setChecked(bool(c.get("vibrant_text", True)))
            self.cb_vibrant.setEnabled(self.cb_auto_text.isChecked())
            self.cb_auto_accent.setChecked(bool(c.get("auto_accent", True)))
            self.sw_accent._set(c.get("accent", DEFAULT_ACCENT))
            self._mark_chip()
            self._mark_preset()
            self.ed_palette.setText(", ".join(c.get("task_colors", [])))
            self.ed_bg.setText(c.get("background_image") or "")
            self._panel_state()
            self._reload_cals()
        finally:
            self._loading = False
        self._update_preview()

    def refresh_from(self, cfg):
        """The tray menu changed a setting: show it here too.

        Only the settings the tray changed are taken; anything you were
        still editing here stays as it was.
        """
        base = getattr(self, "_base", {})
        changed = {k: v for k, v in cfg.items()
                   if not str(k).startswith("_") and base.get(k) != v}
        dirty = getattr(self, "_dirty", False)
        mine = self.collect() if dirty else dict(self.cfg)
        mine.update(changed)
        self.cfg = mine
        self.calendars = [dict(c) for c in self.cfg.get("calendars", [])]
        self.load_values()
        self._base = {k: v for k, v in cfg.items() if not str(k).startswith("_")}
        self._set_dirty(dirty)

    def showEvent(self, event):
        super().showEvent(event)
        self._restyle(self.cb_dark_mode.isChecked())
        self._update_preview()

    # ---------- calendars list ----------
    def _reload_cals(self):
        self.lst_cal.blockSignals(True)
        self.lst_cal.clear()
        for cal in self.calendars:
            # Name and kind only: links can be secret, so the address is
            # left to the tooltip.
            kind = CAL_KINDS.get(cal.get("type"), "Calendar")
            value = str(cal.get("value", ""))
            if cal.get("type") == "ics" and value.startswith(GOOGLE_ICAL_PREFIX):
                kind = "Google (link)"
            elif cal.get("type") == "ics" and "icloud.com" in value:
                kind = "iCloud (link)"
            elif cal.get("type") == "ics" and not value.lower().startswith(
                    ("http://", "https://", "webcal://")):
                kind = "File"
            text = f"{cal.get('name', 'Calendar')}    ·    {kind}"
            item = QListWidgetItem(text)
            shown = value if len(value) <= 70 else value[:44] + "…" + value[-20:]
            item.setToolTip(shown)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if cal.get("enabled", True)
                               else Qt.CheckState.Unchecked)
            item.setIcon(_swatch_icon(cal.get("color", ACCENT)))
            self.lst_cal.addItem(item)
        self.lst_cal.blockSignals(False)
        empty = not self.calendars
        self.lst_cal.setVisible(not empty)
        self.lbl_no_cals.setVisible(empty)
        self._google_state()
        self._outlook_state()
        self._apple_state()
        self._side_status()

    def _side_status(self):
        on = [c for c in self.calendars if c.get("enabled", True)]
        n = len(on)
        if not self.calendars:
            text = "No calendars connected"
        else:
            text = f"{n} calendar{'' if n == 1 else 's'} on the desktop"
        if self.live is not None:
            try:
                status = (self.live.sync_status or "").strip()
                if status:
                    text += "\n" + status
            except RuntimeError:
                self.live = None
        self.lbl_side_status.setText(text)

    def _apple_state(self):
        on = any(c.get("type") == "apple" for c in self.calendars)
        self.tile_apple.pill.setVisible(on)
        self.btn_apple.setText("Add Again..." if on else "Sign In...")

    def _outlook_state(self):
        try:
            from integrations import outlook
            on = outlook.is_signed_in()
            self.tile_outlook.pill.setVisible(on)
            if on:
                self.btn_outlook.setText("Manage...")
                self.lbl_outlook.setText("Connected. Add calendars again or "
                                         "sign out.")
            else:
                self.btn_outlook.setText("Sign In...")
                self.lbl_outlook.setText("Outlook, Hotmail or Microsoft 365. "
                                         "Sign in once in the browser.")
        except Exception:
            self.lbl_outlook.setText("")

    def _outlook_login(self):
        from integrations import outlook
        if outlook.is_signed_in():
            box = QMessageBox(self)
            box.setWindowTitle("Outlook")
            box.setText("Outlook is connected on this computer.")
            add = box.addButton("Add calendars again", QMessageBox.ButtonRole.AcceptRole)
            out = box.addButton("Sign out", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            if box.clickedButton() is out:
                outlook.sign_out()
                self.calendars = [c for c in self.calendars if c.get("type") != "outlook"]
                self._reload_cals()
                self._apply(quiet=True)
                return
            if box.clickedButton() is not add:
                return
        if not outlook.has_client():
            cid, ok = QInputDialog.getText(
                self, "Outlook Sign In",
                "This copy of the app has no Microsoft app ID yet.\n"
                "Paste the Application (client) ID from your app registration\n"
                "in Microsoft Entra (see the README, \"Outlook sign-in\"):")
            cid = (cid or "").strip()
            if not ok or not cid:
                return
            self.cfg["ms_client_id"] = cid
            try:
                saved = load_config()
                saved["ms_client_id"] = cid
                save_config(saved)
            except Exception:
                pass
        if not outlook.is_signed_in():
            if not self._run_blocking("Outlook Sign In",
                                      "Finish signing in to Microsoft in your browser.\n"
                                      "This window closes by itself when you are done.",
                                      outlook.sign_in):
                return
        try:
            cals = outlook.list_calendars()
        except Exception as e:
            QMessageBox.warning(self, "Outlook", "Could not read your calendars: " + str(e))
            return
        for name, cid, colour in cals:
            same = [c for c in self.calendars
                    if c.get("type") == "outlook" and c.get("value") == cid]
            if same:
                same[0]["enabled"] = True
            else:
                self.calendars.append({"name": name, "type": "outlook", "value": cid,
                                       "color": colour or "#2ec5d3", "enabled": True})
        self._reload_cals()
        self._apply(quiet=True)
        if self.on_sync:
            self.on_sync()

    def _run_blocking(self, title, text, fn):
        """Run fn in the background with a small waiting box. True on success."""
        import threading
        from PyQt6.QtWidgets import QProgressDialog
        from PyQt6.QtCore import QEventLoop
        state = {}

        def work():
            try:
                fn()
                state["ok"] = True
            except Exception as e:
                state["err"] = str(e)

        th = threading.Thread(target=work, daemon=True)
        th.start()
        dlg = QProgressDialog(text, "Cancel", 0, 0, self)
        dlg.setWindowTitle(title)
        dlg.setMinimumDuration(0)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.show()
        loop = QEventLoop()
        timer = QTimer()
        timer.timeout.connect(lambda: (not th.is_alive() or dlg.wasCanceled()) and loop.quit())
        timer.start(200)
        loop.exec()
        timer.stop()
        dlg.close()
        if dlg.wasCanceled() and th.is_alive():
            return False
        if state.get("err"):
            QMessageBox.warning(self, title, "Sign-in did not work: " + state["err"])
            return False
        return bool(state.get("ok"))

    def _google_state(self):
        """Text next to the Google button. No network call here."""
        try:
            from integrations import google_auth as ga
            signed_in = False
            if not ga.has_client():
                self.btn_google.setText("Sign In Instead")
                self.lbl_google.setText("Advanced: sign in to Google instead of "
                                        "pasting a link. The button walks you "
                                        "through the setup.")
            elif os.path.exists(ga.TOKEN_PATH):
                signed_in = True
                self.btn_google.setText("Signed In...")
                self.lbl_google.setText("Google is signed in on this computer. "
                                        "Press for more calendars or to sign out.")
            elif ga.uses_app_key():
                self.btn_google.setText("Sign In Instead")
                self.lbl_google.setText("Advanced: sign in instead of pasting a "
                                        "link. Google shows an \"unverified app\" "
                                        "warning; press Advanced, then continue.")
            else:
                self.btn_google.setText("Finish Sign-In...")
                self.lbl_google.setText("The key file is saved. Sign in once to "
                                        "finish.")
            self.btn_google.setToolTip(self.lbl_google.text())
            linked = any(str(c.get("value", "")).startswith(GOOGLE_ICAL_PREFIX)
                         or c.get("type") == "google" for c in self.calendars)
            self.tile_google.pill.setVisible(signed_in or linked)
        except Exception:
            self.lbl_google.setText("")

    def _google_login(self):
        from ui.google_login import GoogleLoginDialog
        dlg = GoogleLoginDialog(self, self.cfg.get("accent", DEFAULT_ACCENT))
        if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.selected_calendars:
            return
        for cal in dlg.selected_calendars:
            same = [c for c in self.calendars
                    if c.get("type") == "google" and c.get("value") == cal["value"]]
            if same:
                same[0]["enabled"] = True
            else:
                self.calendars.append(cal)
        self._reload_cals()
        self._apply(quiet=True)
        if self.on_sync:
            self.on_sync()

    def _google_link(self):
        dlg = GoogleLinkDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        url, name = dlg.result_link()
        same = [c for c in self.calendars if c.get("value") == url]
        if same:
            same[0]["enabled"] = True
        else:
            self.calendars.append({"name": name, "type": "ics", "value": url,
                                   "color": self.cfg.get("source_colors", {})
                                   .get("google", "#5b8cff"), "enabled": True})
        self._reload_cals()
        self._apply(quiet=True)
        if self.on_sync:
            self.on_sync()

    def _apple_login(self):
        user, ok = QInputDialog.getText(
            self, "Apple Sign In", "Apple ID (email):")
        if not ok or not user.strip():
            return
        pwd, ok = QInputDialog.getText(
            self, "Apple Sign In",
            "App-specific password (from account.apple.com):",
            QLineEdit.EchoMode.Password)
        if not ok or not pwd.strip():
            return
        from integrations.apple_calendar import clean_password
        user, pwd = user.strip(), clean_password(pwd)
        found = {}
        if not self._run_blocking(
                "Apple Sign In", "Signing in to iCloud...",
                lambda: found.update(cals=apple_list_calendars(user, pwd))):
            return
        for name, url, color in found.get("cals", []):
            same = [c for c in self.calendars
                    if c.get("type") == "apple" and c.get("value") == url]
            if same:
                same[0]["enabled"] = True
                same[0]["apple_user"] = user
                same[0]["apple_pass"] = pwd
            else:
                self.calendars.append({"name": name or "Apple Calendar",
                                       "type": "apple", "value": url,
                                       "color": color or "#9ece6a",
                                       "enabled": True,
                                       "apple_user": user,
                                       "apple_pass": pwd})
        self._reload_cals()
        self._apply(quiet=True)
        if self.on_sync:
            self.on_sync()

    def _cal_checked(self, item):
        i = self.lst_cal.row(item)
        if 0 <= i < len(self.calendars):
            self.calendars[i]["enabled"] = item.checkState() == Qt.CheckState.Checked
            self._set_dirty(True)

    def _type_changed(self, *args):
        is_google = self.cb_cal_type.currentData() == "google"
        example = "~/Documents/file.ics" if MAC else "C:\\path\\file.ics"
        self.ed_cal_value.setPlaceholderText(
            "Calendar ID (usually primary)" if is_google
            else "https://... .ics or " + example)

    def _focus_add_form(self):
        """Scroll down to the link-or-file card and put the cursor in it."""
        area = self.stack.currentWidget()
        if isinstance(area, QScrollArea):
            area.ensureWidgetVisible(self.card_add, 0, 40)
        self.cb_cal_type.setCurrentIndex(max(0, self.cb_cal_type.findData("ics")))
        self.ed_cal_value.setFocus()

    def _apply_preset(self, preset):
        """Use a colour preset: panel on in its colours, its accent and text."""
        was = self._loading
        self._loading = True        # one preview update at the end, not six
        try:
            self.cb_auto_accent.setChecked(False)
            self.cb_auto_text.setChecked(False)
            self.cb_panel.setChecked(True)
            self.cb_auto_panel.setChecked(False)
            if self.sl_opacity.value() < 30:
                self.sl_opacity.setValue(45)
            self.sw_start._set(preset["gradient_start"])
            self.sw_end._set(preset["gradient_end"])
            self.sw_accent._set(preset["accent"])
            self.sw_text._set(preset["text_color"])
        finally:
            self._loading = was
        self._panel_state()
        self._mark_chip()
        self._mark_preset()
        self._changed()

    def _mark_preset(self, *args):
        """Outline the preset whose colours are all in use right now."""
        now = (self.sw_start.color.lower(), self.sw_end.color.lower(),
               self.sw_accent.color.lower(), self.sw_text.color.lower())
        custom_panel = self.cb_panel.isChecked() and not self.cb_auto_panel.isChecked()
        manual = not self.cb_auto_accent.isChecked() and not self.cb_auto_text.isChecked()
        for tile in getattr(self, "preset_tiles", []):
            pr = tile.preset
            same = (pr["gradient_start"], pr["gradient_end"], pr["accent"],
                    pr["text_color"]) == now
            tile.set_selected(same and custom_panel and manual)

    def _accent_preset(self, colour):
        self.sw_accent._set(colour)
        self.sw_accent.changed.emit(self.sw_accent.color)

    def _mark_chip(self, *args):
        colour = self.sw_accent.color.lower()
        for chip in getattr(self, "accent_chips", []):
            chip.set_selected(chip.color.lower() == colour)

    def _whats_new(self):
        try:
            from ui.whats_new import notes_for
            lines = notes_for(__version__)
        except Exception:
            lines = []
        box = QMessageBox(self)
        box.setWindowTitle("What's new")
        box.setText(f"<b>Desktop Calendar {__version__}</b>")
        if lines:
            box.setInformativeText("<ul style='margin-left:-24px'>" + "".join(
                f"<li style='margin-bottom:4px'>{line}</li>" for line in lines)
                + "</ul>")
        else:
            box.setInformativeText("See the website for the full list of changes.")
        site = box.addButton("Open the website", QMessageBox.ButtonRole.HelpRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is site:
            self._open_website()

    def _open_website(self):
        from ui.overlay import open_link
        open_link(WEBSITE_URL)

    def _choose_ics(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose an .ics file", "",
                                              "Calendar files (*.ics);;All files (*)")
        if path:
            self.ed_cal_value.setText(path)
            if not self.ed_cal_name.text().strip():
                self.ed_cal_name.setText(os.path.basename(path))

    def _add_cal(self):
        value = self.ed_cal_value.text().strip()
        if not value:
            QMessageBox.warning(self, "Missing address",
                                "Type the calendar address, or choose an .ics file.")
            return
        ctype = self.cb_cal_type.currentData()
        name = self.ed_cal_name.text().strip() or (
            "Google Calendar" if ctype == "google" else "Calendar")
        self.calendars.append({"name": name, "type": ctype, "value": value,
                               "color": self.sw_cal.color, "enabled": True})
        self.ed_cal_name.clear()
        self.ed_cal_value.clear()
        self._reload_cals()
        self._set_dirty(True)

    def _remove_cal(self):
        i = self.lst_cal.currentRow()
        if 0 <= i < len(self.calendars):
            del self.calendars[i]
            self._reload_cals()
            self._set_dirty(True)

    def _sync_now(self):
        self._apply(quiet=True)
        if self.on_sync:
            self.on_sync()
            QMessageBox.information(self, "Sync", "Sync started. Events update in a moment.")
        else:
            QMessageBox.information(self, "Sync", "Save first, then sync from the tray menu.")

    def _clean_now(self):
        n = dedupe_all()
        QMessageBox.information(self, "Duplicates",
                                f"Removed {n} duplicate task{'' if n == 1 else 's'}.")
        self._refresh_overlay()

    def _open_day(self):
        date_str = self.ed_date.date().toString("yyyy-MM-dd")
        dlg = DayDetailDialog(self, date_str, self.collect())
        dlg.exec()
        self._refresh_overlay()
        self.preview.update()

    def _refresh_overlay(self):
        """Tasks changed: redraw the desktop widget with its own settings."""
        try:
            from config import load as _load
            if self.on_apply:
                self.on_apply(_load())
        except Exception:
            pass

    def _reset_clock(self):
        self.cfg["clock_pos"] = None
        self.cfg["clock_positions"] = {}
        self.cfg["title_positions"] = {}
        self.cfg["weather_pos"] = None
        for key in ("clock_scale", "title_scale", "weather_scale"):
            self.cfg[key] = 1.0
        self._apply(quiet=True)
        self._update_preview()
        self.lbl_state.setText("Clock, month title and weather moved back")

    def _reset_layout(self):
        self.cfg["window_pos"] = None
        self._apply(quiet=True)
        self._update_preview()
        self.lbl_state.setText("Moved back to the corner")

    # ---------- save ----------
    def collect(self):
        c = dict(self.cfg)
        c["show_clock"] = self.cb_show_clock.isChecked()
        c["clock_24h"] = self.cb_clock_24h.isChecked()
        c["show_weather"] = self.cb_show_weather.isChecked()
        c["weather_style"] = self.cb_weather_style.currentData() or DEFAULT_STYLE
        c["show_next_up"] = self.cb_next_up.isChecked()
        c["remind_minutes"] = int(self.spin_remind.value())
        c["headsup_minutes"] = int(self.spin_headsup.value())
        c["evening_nudge"] = self.cb_evening.isChecked()
        c["evening_time"] = self.time_evening.time().toString("HH:mm")
        c["clock_draggable"] = self.cb_clock_drag.isChecked()
        c["sync_interval_minutes"] = int(self.spin_interval.value())
        c["dedupe_sync"] = self.cb_dedupe.isChecked()
        c["layout"] = self.cb_layout.currentData() or "corner"
        c["opacity"] = self.sl_opacity.value() / 100.0
        c["calendar_opacity"] = self.sl_see.value() / 100.0
        c["edge_snap"] = self.cb_edge_snap.isChecked()
        c["fade_in"] = self.cb_fade_in.isChecked()
        c["desktop_only"] = self.cb_desktop_only.isChecked()
        c["keep_icons_on_top"] = self.cb_icons_on_top.isChecked()
        c["view"] = self.cb_view.currentData() or "month"
        c["week_start"] = self.cb_week_start.currentData() or "monday"
        c["start_with_windows"] = self.cb_startup.isChecked()
        c["dark_mode"] = self.cb_dark_mode.isChecked()
        c["font_family"] = self.cb_font.currentData() or "Limelight"
        c["font_scale"] = float(self.spin_scale.value())
        c["bold_days"] = self.cb_bold_days.isChecked()
        c["small_text_boost"] = float(self.cb_small_text.currentData() or 1.2)
        c["screen_index"] = max(0, self.cb_screen.currentIndex())
        c["gradient_enabled"] = self.cb_panel.isChecked()
        c["auto_panel"] = self.cb_auto_panel.isChecked()
        c["gradient_start"] = self.sw_start.color
        c["gradient_end"] = self.sw_end.color
        c["text_color"] = self.sw_text.color
        c["auto_text"] = self.cb_auto_text.isChecked()
        c["vibrant_text"] = self.cb_vibrant.isChecked()
        c["auto_accent"] = self.cb_auto_accent.isChecked()
        c["accent"] = self.sw_accent.color
        palette = [p.strip() for p in self.ed_palette.text().split(",")
                   if p.strip() and QColor(p.strip()).isValid()]
        if palette:
            c["task_colors"] = palette
        c["calendars"] = [dict(x) for x in self.calendars]
        c["source_colors"] = {
            calendar_source(x): x.get("color", ACCENT) for x in self.calendars
        }
        bg = (self.ed_bg.text() or "").strip()
        c["background_image"] = bg if bg else None
        return c

    def _apply(self, quiet=False):
        self.cfg = self.collect()
        self._base = dict(self.cfg)
        save_config(self.cfg)
        if self.cb_startup.isEnabled():
            set_startup(self.cb_startup.isChecked())
        if self.on_apply:
            self.on_apply(dict(self.cfg))
        self._set_dirty(False)
        if not quiet:
            self.lbl_state.setText("Saved")
        return self.cfg

    def _save(self):
        self._apply()
        self.accept()

    def reject(self):
        if getattr(self, "_dirty", False):
            ask = QMessageBox(self)
            ask.setWindowTitle("Unsaved changes")
            ask.setText("Save your changes before closing?")
            ask.setStandardButtons(QMessageBox.StandardButton.Save |
                                   QMessageBox.StandardButton.Discard |
                                   QMessageBox.StandardButton.Cancel)
            ask.setDefaultButton(QMessageBox.StandardButton.Save)
            answer = ask.exec()
            if answer == QMessageBox.StandardButton.Cancel:
                return
            if answer == QMessageBox.StandardButton.Save:
                self._apply(quiet=True)
        super().reject()
