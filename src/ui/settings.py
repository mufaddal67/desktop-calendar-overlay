"""Settings window: a sidebar of pages, the options, and a live preview.

The preview on the right is the real calendar, drawn by the same code as the
desktop widget, on top of your own wallpaper, at the place it sits on screen.
"""
import datetime
import os
import sys

from PyQt6.QtCore import Qt, QDate, QPoint, QRect, QRectF, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QPainter, QPainterPath, QPixmap, QRegion,
                         QLinearGradient, QRadialGradient, QPen, QFont)
from PyQt6.QtWidgets import (QApplication, QDialog, QVBoxLayout,
                             QHBoxLayout, QFormLayout, QGroupBox, QLabel,
                             QCheckBox, QComboBox, QLineEdit, QPushButton,
                             QListWidget, QListWidgetItem, QSpinBox,
                             QDoubleSpinBox, QSlider, QStackedWidget, QWidget,
                             QDateEdit, QColorDialog, QMessageBox, QFileDialog,
                             QFrame, QScrollArea, QInputDialog, QTimeEdit)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import load as load_config, save as save_config, calendar_source
from storage import dedupe_all, tasks_for
from ui.overlay import (DayDetailDialog, ScreenEyedropper, Overlay,
                        _swatch_icon, load_bundled_fonts)
from integrations.apple_calendar import list_calendars as apple_list_calendars
from ui.startup import (is_available as startup_available,
                        set_enabled as set_startup)
from ui.theme import (settings_qss, apply_dark_title_bar, DEFAULT_ACCENT,
                      ACCENT, ink_for)
from version import __version__

CAL_TYPES = [("iCal link or file (Google, Outlook, iCloud, .ics)", "ics"),
             ("Google Calendar (signed in)", "google")]

LAYOUT_NAMES = {"corner": "Corner widget", "fullwall": "Full wallpaper",
                "tray": "Tray only"}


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
        self.setMinimumSize(300, 360)
        # Tick with the real clock, so the preview never shows a stale time.
        self._clock = QTimer(self)
        self._clock.timeout.connect(self.update)
        self._clock.start(15000)

    def set_config(self, cfg):
        self.cfg = dict(cfg)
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
        ov.now = datetime.datetime.now()
        ov.sync_status = ""
        if self._live_matches():
            ov.sync_status = self.live.sync_status or ""
            # Same saved clock spots: use where the clock is right now.
            if self.live.cfg.get("clock_positions") == cfg.get("clock_positions"):
                ov._clock_offset = list(self.live._clock_offset)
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
        p.drawPixmap(target, buf, QRectF(buf.rect()))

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
                       "Hidden until you click the tray icon")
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


def _section(title):
    box = QGroupBox(title)
    form = QFormLayout(box)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setHorizontalSpacing(18)
    form.setVerticalSpacing(10)
    box.form = form
    return box


def _color_row(color):
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    sw = ColorSwatch(color)
    lay.addWidget(sw)
    lay.addStretch(1)
    return row, sw


PAGES = (
    ("Appearance", "Colours, glass panel and text. The preview on the right "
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
        self.setMinimumSize(1040, 700)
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
        side.setFixedWidth(210)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 20, 14, 16)
        sl.setSpacing(4)
        title = QLabel("DESKTOP CALENDAR")
        title.setObjectName("AppTitle")
        ver = QLabel("Version " + __version__)
        ver.setObjectName("AppSubtitle")
        sl.addWidget(title)
        sl.addWidget(ver)
        sl.addSpacing(18)
        self.nav = QListWidget()
        self.nav.setObjectName("NavSidebar")
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setCursor(Qt.CursorShape.PointingHandCursor)
        sl.addWidget(self.nav, 1)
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
        prev.setFixedWidth(360)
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
        self.lbl_state.setObjectName("FieldHint")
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
        self.show_page(0)
        self._set_dirty(False)

    # ---------- look ----------
    def _restyle(self, dark=None):
        if dark is None:
            dark = bool(self.cfg.get("dark_mode", False))
        self.setStyleSheet(settings_qss(self.cfg.get("accent", DEFAULT_ACCENT), dark=dark))
        apply_dark_title_bar(self, dark)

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
        self.nav.addItem(item)

    def _capitalise_labels(self):
        """Capitals for section titles, field labels and buttons."""
        for box in self.findChildren(QGroupBox):
            box.setTitle(_caps(box.title()))
            form = box.layout()
            if not isinstance(form, QFormLayout):
                continue
            for row in range(form.rowCount()):
                item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                if item and item.widget() and isinstance(item.widget(), QLabel):
                    label = item.widget()
                    label.setText(_caps(label.text()))
        for button in self.findChildren(QPushButton):
            if isinstance(button, ColorSwatch) or not button.text():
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
        v.setSpacing(4)
        return page, v

    def _colour_tab(self):
        page, v = self._page()

        match = _section("Wallpaper matching")
        self.cb_auto_accent = QCheckBox("Pick colours that stand out against my wallpaper")
        self.cb_auto_accent.setToolTip(
            "Reads the wallpaper behind the calendar and uses its opposite "
            "colour for today, the date line and the outline of every day.")
        match.form.addRow(self.cb_auto_accent)
        self.cb_auto_text = QCheckBox("Light text on dark wallpapers, dark text on light ones")
        match.form.addRow(self.cb_auto_text)
        match.form.addRow(_heading("The calendar looks at the wallpaper again "
                                   "every few minutes, so a new wallpaper is "
                                   "picked up by itself."))
        v.addWidget(match)

        panel = _section("Glass panel")
        self.cb_panel = QCheckBox("Show a glass panel behind the calendar")
        self.cb_panel.toggled.connect(self._panel_state)
        panel.form.addRow(self.cb_panel)
        row, self.sl_opacity, self.lbl_opacity = self._strength_row()
        panel.form.addRow("Strength", row)
        self.cb_auto_panel = QCheckBox("Tint the panel from the wallpaper")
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
        text.form.addRow("Size", self.spin_scale)
        v.addWidget(text)

        win = _section("This window")
        self.cb_dark_mode = QCheckBox("Dark mode")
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
        self.cb_layout.addItem("Tray only: opens from the tray icon", "tray")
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
        self.cb_desktop_only = QCheckBox("Keep it on the desktop, behind other apps")
        self.cb_icons_on_top = QCheckBox("Keep the desktop icons in front of it (full wallpaper)")
        self.cb_icons_on_top.setToolTip(
            "Full wallpaper only. The icons stay on top of the calendar.")
        self.cb_edge_snap = QCheckBox("Snap to the screen edges when I drag it")
        self.cb_fade_in = QCheckBox("Fade in when it appears")
        self.cb_startup = QCheckBox("Open when I sign in")
        if not startup_available():
            self.cb_startup.setEnabled(False)
            self.cb_startup.setText("Open when I sign in (not available here)")
        for cb in (self.cb_desktop_only, self.cb_icons_on_top, self.cb_edge_snap,
                   self.cb_fade_in, self.cb_startup):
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
        self.cb_show_clock = QCheckBox("Show the clock and date")
        self.cb_clock_24h = QCheckBox("24-hour time")
        self.cb_clock_drag = QCheckBox("Let me drag the clock to a new spot")
        for cb in (self.cb_show_clock, self.cb_clock_24h, self.cb_clock_drag):
            clock.form.addRow(cb)
        reset = QPushButton("Reset clock position")
        reset.clicked.connect(self._reset_clock)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(reset)
        rl.addStretch(1)
        clock.form.addRow(row)
        v.addWidget(clock)

        upcoming = _section("Coming up")
        self.cb_next_up = QCheckBox("Show what is next today at the bottom of the calendar")
        upcoming.form.addRow(self.cb_next_up)
        self.spin_remind = QSpinBox()
        self.spin_remind.setRange(0, 120)
        self.spin_remind.setSuffix(" min before")
        self.spin_remind.setSpecialValueText("Off")
        upcoming.form.addRow("Remind me", self.spin_remind)
        self.spin_headsup = QSpinBox()
        self.spin_headsup.setRange(0, 180)
        self.spin_headsup.setSingleStep(15)
        self.spin_headsup.setSuffix(" min before")
        self.spin_headsup.setSpecialValueText("Off")
        upcoming.form.addRow("Early heads-up", self.spin_headsup)
        self.cb_evening = QCheckBox("Evening note about tomorrow at")
        self.time_evening = QTimeEdit()
        self.time_evening.setDisplayFormat("HH:mm")
        self.cb_evening.toggled.connect(self.time_evening.setEnabled)
        ev_row = QWidget()
        evl = QHBoxLayout(ev_row)
        evl.setContentsMargins(0, 0, 0, 0)
        evl.addWidget(self.cb_evening)
        evl.addWidget(self.time_evening)
        evl.addStretch(1)
        upcoming.form.addRow(ev_row)
        upcoming.form.addRow(_heading("Reminders appear as a small notice from the "
                                      "tray icon, never a window. Online meetings "
                                      "get a Join Now button on the calendar 10 "
                                      "minutes before they start."))
        v.addWidget(upcoming)

        months = _section("Moving around")
        months.form.addRow(_heading("Use the round arrows next to the month, or "
                                    "the arrow keys. Today, or the T key, jumps "
                                    "back to the current month."))
        v.addWidget(months)
        v.addStretch(1)
        return page

    def _calendar_sync_tab(self):
        page, v = self._page()
        v.setSpacing(10)

        # Google by its private iCal link: no sign-in, no "unverified app"
        # warning from Google, works for any Google account.
        glink = QHBoxLayout()
        glink.setSpacing(12)
        self.btn_google_link = QPushButton("Add Google Calendar...")
        self.btn_google_link.setObjectName("Primary")
        self.btn_google_link.clicked.connect(self._google_link)
        lbl_glink = QLabel("Google Calendar: copy your calendar's secret iCal "
                           "address and paste it in. No sign-in needed.")
        lbl_glink.setObjectName("Hint")
        lbl_glink.setWordWrap(True)
        glink.addWidget(self.btn_google_link, 0)
        glink.addWidget(lbl_glink, 1)
        v.addLayout(glink)

        goog = QHBoxLayout()
        goog.setSpacing(12)
        self.btn_google = QPushButton("Sign in with Google...")
        self.btn_google.clicked.connect(self._google_login)
        self.lbl_google = QLabel("")
        self.lbl_google.setObjectName("Hint")
        self.lbl_google.setWordWrap(True)
        goog.addWidget(self.btn_google, 0)
        goog.addWidget(self.lbl_google, 1)
        v.addLayout(goog)

        apple_row = QHBoxLayout()
        apple_row.setSpacing(12)
        self.btn_apple = QPushButton("Sign in with Apple...")
        self.btn_apple.clicked.connect(self._apple_login)
        lbl_apple = QLabel("Apple iCloud: sign in with your Apple ID and an "
                           "app-specific password.")
        lbl_apple.setObjectName("Hint")
        lbl_apple.setWordWrap(True)
        apple_row.addWidget(self.btn_apple, 0)
        apple_row.addWidget(lbl_apple, 1)
        v.addLayout(apple_row)

        ms_row = QHBoxLayout()
        ms_row.setSpacing(12)
        self.btn_outlook = QPushButton("Sign in with Outlook...")
        self.btn_outlook.clicked.connect(self._outlook_login)
        self.lbl_outlook = QLabel("")
        self.lbl_outlook.setObjectName("Hint")
        self.lbl_outlook.setWordWrap(True)
        ms_row.addWidget(self.btn_outlook, 0)
        ms_row.addWidget(self.lbl_outlook, 1)
        v.addLayout(ms_row)

        self.lst_cal = QListWidget()
        self.lst_cal.setMinimumHeight(140)
        self.lst_cal.itemChanged.connect(self._cal_checked)
        v.addWidget(self.lst_cal, 1)

        row = QHBoxLayout()
        rm = QPushButton("Remove selected")
        rm.clicked.connect(self._remove_cal)
        syn = QPushButton("Sync now")
        syn.clicked.connect(self._sync_now)
        clean = QPushButton("Remove duplicates")
        clean.clicked.connect(self._clean_now)
        row.addWidget(rm)
        row.addWidget(syn)
        row.addWidget(clean)
        row.addStretch(1)
        v.addLayout(row)

        add = _section("Add a calendar")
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
        add.form.addRow("", _heading("Apple iCloud: on iCloud.com open Calendar, "
                                     "share a calendar, turn on Public Calendar, "
                                     "copy the link and paste it above."))
        v.addWidget(add)

        sync = _section("Sync")
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 720)
        self.spin_interval.setSuffix(" minutes")
        sync.form.addRow("Check for new events every", self.spin_interval)
        self.cb_dedupe = QCheckBox("Remove duplicate events from many calendars")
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
        if c.get("auto_accent", True):
            bits.append("colours from your wallpaper")
        self.preview_caption.setText(" · ".join(bits).capitalize())

    # ---------- load current values ----------
    def load_values(self):
        self._loading = True
        try:
            c = self.cfg
            self.cb_show_clock.setChecked(bool(c.get("show_clock", True)))
            self.cb_clock_24h.setChecked(bool(c.get("clock_24h", True)))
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
            self.cb_screen.setCurrentIndex(min(int(c.get("screen_index", 0)),
                                               max(0, self.cb_screen.count() - 1)))
            self.cb_panel.setChecked(bool(c.get("gradient_enabled", True)))
            self.cb_auto_panel.setChecked(bool(c.get("auto_panel", True)))
            self.sw_start._set(c.get("gradient_start", "#f3efe6"))
            self.sw_end._set(c.get("gradient_end", "#e3dccb"))
            self.sw_text._set(c.get("text_color", "#14161b"))
            self.cb_auto_text.setChecked(bool(c.get("auto_text", True)))
            self.cb_auto_accent.setChecked(bool(c.get("auto_accent", True)))
            self.sw_accent._set(c.get("accent", DEFAULT_ACCENT))
            self.ed_palette.setText(", ".join(c.get("task_colors", [])))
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
            text = f"{cal.get('name', 'Calendar')}  -  {cal.get('value', '')}"
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if cal.get("enabled", True)
                               else Qt.CheckState.Unchecked)
            item.setIcon(_swatch_icon(cal.get("color", ACCENT)))
            self.lst_cal.addItem(item)
        self.lst_cal.blockSignals(False)
        self._google_state()
        self._outlook_state()

    def _outlook_state(self):
        try:
            from integrations import outlook
            if outlook.is_signed_in():
                self.btn_outlook.setText("Outlook Calendars...")
                self.lbl_outlook.setText("Outlook / Microsoft 365 is connected. "
                                         "Press the button to add calendars again "
                                         "or to sign out.")
            else:
                self.btn_outlook.setText("Sign In With Outlook...")
                self.lbl_outlook.setText("Outlook, Hotmail or Microsoft 365: sign "
                                         "in once in the browser and every "
                                         "calendar on the account syncs.")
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
            if not ga.has_client():
                self.btn_google.setText("Sign In With Google...")
                self.lbl_google.setText("Google is not connected yet. The button "
                                        "walks you through the setup.")
            elif os.path.exists(ga.TOKEN_PATH):
                self.btn_google.setText("Google Calendars...")
                self.lbl_google.setText("Google is connected on this computer. "
                                        "Your calendars are already added. "
                                        "Press the button for more calendars or "
                                        "to sign out.")
            elif ga.uses_app_key():
                self.btn_google.setText("Sign In With Google...")
                self.lbl_google.setText("Advanced: sign in instead of pasting a "
                                        "link. Google shows an \"unverified app\" "
                                        "warning; press Advanced, then continue.")
            else:
                self.btn_google.setText("Finish Google Sign-In...")
                self.lbl_google.setText("The key file is saved. Sign in once to "
                                        "finish.")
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
        self.ed_cal_value.setPlaceholderText(
            "Calendar ID (usually primary)" if is_google
            else "https://... .ics or C:\\path\\file.ics")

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
        self._apply(quiet=True)
        self._update_preview()
        self.lbl_state.setText("Clock moved back")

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
        c["screen_index"] = max(0, self.cb_screen.currentIndex())
        c["gradient_enabled"] = self.cb_panel.isChecked()
        c["auto_panel"] = self.cb_auto_panel.isChecked()
        c["gradient_start"] = self.sw_start.color
        c["gradient_end"] = self.sw_end.color
        c["text_color"] = self.sw_text.color
        c["auto_text"] = self.cb_auto_text.isChecked()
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
