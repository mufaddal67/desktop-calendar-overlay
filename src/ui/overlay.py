"""Desktop calendar overlay window with multiple layouts."""
import datetime, os, sys, time

from PyQt6.QtCore import (Qt, QTimer, QRect, QRectF, QPoint, QPointF,
                          QPropertyAnimation, QEasingCurve, pyqtSignal)
from PyQt6.QtGui import (QPainter, QColor, QFont, QPen, QLinearGradient,
                         QRadialGradient, QPixmap, QPainterPath,
                         QFontMetricsF)
from PyQt6.QtWidgets import (QWidget, QApplication, QDialog, QVBoxLayout,
                             QHBoxLayout, QLineEdit, QPushButton,
                             QComboBox, QListWidget, QListWidgetItem,
                             QColorDialog, QLabel, QFrame)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (load as load_config, save as save_config,
                    calendar_source)
from storage import (merge_external, prune_sources, tasks_for, add_task,
                     delete_task, update_task)
from calendar_model import first_weekday, month_grid, MONTHS, today
from integrations.google_calendar import is_available as g_ok, fetch_events as g_fetch
from integrations.ical import parse_ics
from integrations.apple_calendar import fetch_events as apple_fetch
from ui.theme import settings_qss

CARD_RADIUS = 24

LIGHT_INK = "#f5f7fb"
DARK_INK = "#14161b"

# The platform's modern UI font, tried in order when the font is "System".
SYSTEM_FONTS = ("Segoe UI Variable Display", "Segoe UI Variable Text",
                "SF Pro Display", "SF Pro Text", "Helvetica Neue", "Inter",
                "Segoe UI")
_FAMILY = {}


# Display fonts look best in capitals and only come in one weight. Small
# text (tasks, buttons, status) uses the system sans next to them.
DISPLAY_FONTS = {"Limelight"}


def load_bundled_fonts():
    """Register the fonts shipped in assets/fonts (Limelight, as on the site)."""
    if _FAMILY.get("_loaded"):
        return
    _FAMILY["_loaded"] = True
    from PyQt6.QtGui import QFontDatabase
    here = os.path.dirname(os.path.abspath(__file__))
    roots = [getattr(sys, "_MEIPASS", ""),
             os.path.dirname(os.path.dirname(here)),   # repo root
             os.path.dirname(here)]                     # src
    for root in roots:
        folder = os.path.join(root, "assets", "fonts") if root else ""
        if not folder or not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            if name.lower().endswith((".ttf", ".otf")):
                try:
                    QFontDatabase.addApplicationFont(os.path.join(folder, name))
                except Exception:
                    pass
        break


def resolve_family(name):
    """The real font family for a setting; "System" picks a modern one."""
    load_bundled_fonts()
    if name and name != "System":
        return name
    if "System" not in _FAMILY:
        from PyQt6.QtGui import QFontDatabase
        family = ""
        try:
            available = set(QFontDatabase.families())
            for f in SYSTEM_FONTS:
                if f in available:
                    family = f
                    break
            if not family:
                family = QFontDatabase.systemFont(
                    QFontDatabase.SystemFont.GeneralFont).family()
        except Exception:
            family = "Segoe UI"
        _FAMILY["System"] = family
    return _FAMILY["System"]


def _is_display(cfg):
    return cfg.get("font_family", "Limelight") in DISPLAY_FONTS


def _upper(cfg, text):
    """Capitals with a display font like Limelight, as typed otherwise."""
    return text.upper() if _is_display(cfg) else text


def _pt(cfg, size):
    """Point size: the Size setting, and small text made a little larger
    (Settings > Appearance > Small text) so it reads on any monitor."""
    try:
        scale = float(cfg.get("font_scale", 1.0) or 1.0)
    except (TypeError, ValueError):
        scale = 1.0
    try:
        boost = max(1.0, min(1.6, float(cfg.get("small_text_boost", 1.2))))
    except (TypeError, ValueError):
        boost = 1.2
    if size <= 10:
        k = boost
    elif size < 16:
        k = 1.0 + (boost - 1.0) * (16 - size) / 6.0
    else:
        k = 1.0
    return max(5.0, size * scale * k)


def _font(cfg, size, weight=QFont.Weight.Normal, spacing=0.0):
    """The chosen font, for the clock, titles and day numbers."""
    display = _is_display(cfg)
    f = QFont(resolve_family(cfg.get("font_family", "Limelight")))
    f.setPointSizeF(_pt(cfg, size))
    # A display font has one weight: a fake bold or light only smudges it.
    f.setWeight(QFont.Weight.Normal if display else weight)
    if spacing or display:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,
                           max(spacing, 0.6) if display else spacing)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def _body(cfg, size, weight=QFont.Weight.Normal, spacing=0.0):
    """Small text: the chosen font, or a clean sans next to a display font."""
    if not _is_display(cfg):
        return _font(cfg, size, weight, spacing)
    f = QFont(resolve_family("System"))
    f.setPointSizeF(_pt(cfg, size))
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def _bold_days(cfg):
    return bool(cfg.get("bold_days", True))


class _BoldPainter(QPainter):
    """A painter that draws every text a second time, nudged sideways by a
    hair, so all of the calendar's text reads bold. Works with any font,
    including one-weight display fonts that a real bold would smudge."""

    bold = False

    def drawText(self, *args):
        super().drawText(*args)
        if not self.bold:
            return
        dx = max(0.45, self.font().pointSizeF() * 0.028)
        self.save()
        self.translate(dx, 0)
        super().drawText(*args)
        self.restore()


def _draw_text_bold(p, pt, text, color, font, width=0.75):
    """Text thickened by a thin outline in its own colour. A real bold
    weight smudges a display font like Limelight; this stays crisp."""
    path = QPainterPath()
    path.addText(pt, font, text)
    pen = QPen(color, width)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.save()
    p.setPen(pen)
    p.setBrush(color)
    p.drawPath(path)
    p.restore()


def _alpha(color, a):
    """QColor from a colour (hex or QColor) with an alpha 0..1."""
    c = QColor(color)
    if not c.isValid():
        c = QColor("#5b8cff")
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _lum(color):
    c = QColor(color)
    if not c.isValid():
        return 0
    return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()


def _panel_on(cfg):
    try:
        return (bool(cfg.get("gradient_enabled", True)) and
                float(cfg.get("opacity", 0.0)) > 0.01)
    except Exception:
        return False


def _surface_dark(cfg):
    """True when the area behind the text is dark.

    That is the wallpaper (read at start and every few minutes), unless a
    strong custom panel covers it. With nothing to go on, the text colour the
    user picked decides: light text means a dark surface.
    """
    if _panel_on(cfg) and not cfg.get("auto_panel", True):
        try:
            strength = float(cfg.get("opacity", 0.0))
        except Exception:
            strength = 0.0
        if strength >= 0.55:
            lum = (_lum(cfg.get("gradient_start", "#f3efe6")) +
                   _lum(cfg.get("gradient_end", "#e3dccb"))) / 2.0
            return lum < 140
    wall = cfg.get("_auto_dark")
    if isinstance(wall, bool):
        return wall
    return _lum(cfg.get("text_color", DARK_INK)) > 140


def _fit(color, dark):
    """Keep a colour readable: lighter on a dark surface, deeper on a light one.

    Hue and alpha stay as picked.
    """
    c = QColor(color)
    if not c.isValid():
        c = QColor("#5b8cff")
    h, s, l, a = c.getHslF()
    if h < 0:
        h = 0.0
    if dark:
        l = min(0.86, max(l, 0.64))
    else:
        l = max(0.26, min(l, 0.48))
    return QColor.fromHslF(h, s, l, a)


def _brighten(color):
    """Lift a colour for a dark wallpaper (kept for older callers)."""
    return _fit(color, True)


def _auto_light(cfg):
    """True when the text is light because the surface is dark."""
    return bool(_surface_dark(cfg))


def _accent(cfg):
    """Accent for today, the date line and the outline of every day.

    Follows the wallpaper's opposite hue when "auto_accent" is on, otherwise
    the colour the user picked. Either way it is made readable on the
    surface behind it.
    """
    pick = cfg.get("_auto_accent") if cfg.get("auto_accent", True) else None
    c = QColor(pick or cfg.get("accent", "#5b8cff"))
    if not c.isValid():
        c = QColor("#5b8cff")
    return _fit(c, _surface_dark(cfg))


# Bold text colours that rarely appear in wallpapers, so the calendar pops:
# for a dark surface, then for a light one. The second of each pair is used
# when the accent is already close to the first, so the two stay apart.
VIBRANT_ON_DARK = ("#ffd23f", "#ff6fb5")     # strong yellow, hot pink
VIBRANT_ON_LIGHT = ("#8c1c3c", "#0e5f63")    # burgundy, deep teal


def _hue_gap(a, b):
    ha, hb = QColor(a).hslHue(), QColor(b).hslHue()
    if ha < 0 or hb < 0:
        return 180
    d = abs(ha - hb) % 360
    return min(d, 360 - d)


def _vibrant_ink(cfg, dark):
    first, second = VIBRANT_ON_DARK if dark else VIBRANT_ON_LIGHT
    try:
        accent = _accent(cfg)
        if accent.hslSaturation() > 60 and _hue_gap(first, accent) < 35:
            return second
    except Exception:
        pass
    return first


def _ink(cfg, a=255):
    """Text colour: opposite the wallpaper, or the colour the user chose."""
    if cfg.get("auto_text", True):
        dark = _surface_dark(cfg)
        if cfg.get("vibrant_text", True):
            hex_ink = _vibrant_ink(cfg, dark)
        else:
            hex_ink = LIGHT_INK if dark else DARK_INK
    else:
        hex_ink = cfg.get("text_color", DARK_INK)
    c = QColor(hex_ink)
    if not c.isValid():
        c = QColor(DARK_INK)
    c.setAlpha(int(max(0, min(255, a))))
    return c


def _tint(cfg):
    """Glass panel colour when it follows the wallpaper."""
    t = QColor(cfg.get("_auto_tint") or "")
    if t.isValid():
        return t
    return QColor("#0d0f14") if _surface_dark(cfg) else QColor("#f7f8fb")


def _swatch_icon(color, size=14):
    """A small round colour chip for combo boxes."""
    from PyQt6.QtGui import QIcon
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    c = QColor(color)
    p.setBrush(c if c.isValid() else QColor("#5b8cff"))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


_WINPOS = None


_ESC_HOTKEY_ID = 0xDC01


def _foreground_window():
    """Windows: the window that has the keyboard now (0 elsewhere)."""
    if sys.platform != "win32":
        return 0
    try:
        import ctypes
        return int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def _force_front(widget):
    """Really give the calendar the keyboard, so Esc reaches it.

    Windows: activateWindow() alone is often refused (focus-steal guard), and
    the window only looks in front. Joining the input of the window that has
    the focus lets SetForegroundWindow through. macOS: activate the app.
    """
    if sys.platform == "darwin":
        try:
            from macos.desktop import activate_app
            activate_app()
        except Exception:
            pass
        return
    if sys.platform != "win32":
        return
    try:
        import ctypes
        u = ctypes.windll.user32
        k = ctypes.windll.kernel32
        hwnd = int(widget.winId())
        fg = u.GetForegroundWindow()
        if int(fg or 0) == hwnd:
            return
        ours = k.GetCurrentThreadId()
        theirs = u.GetWindowThreadProcessId(fg, None) if fg else 0
        joined = bool(theirs and theirs != ours
                      and u.AttachThreadInput(theirs, ours, True))
        try:
            u.BringWindowToTop(hwnd)
            u.SetForegroundWindow(hwnd)
            u.SetFocus(hwnd)
        finally:
            if joined:
                u.AttachThreadInput(theirs, ours, False)
    except Exception:
        pass


def _esc_hotkey(widget, on):
    """Windows: while Show calendar holds it in front, Esc anywhere sends it
    back, even if another app still has the keyboard."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = int(widget.winId())
        if on:
            if not getattr(widget, "_esc_registered", False):
                widget._esc_registered = bool(
                    u.RegisterHotKey(hwnd, _ESC_HOTKEY_ID, 0x4000, 0x1B))  # MOD_NOREPEAT, VK_ESCAPE
        elif getattr(widget, "_esc_registered", False):
            u.UnregisterHotKey(hwnd, _ESC_HOTKEY_ID)
            widget._esc_registered = False
    except Exception:
        pass


def _pin_bottom(msg_ptr):
    """Rewrite a WM_WINDOWPOSCHANGING message so the window stays at the bottom."""
    global _WINPOS
    import ctypes
    from ctypes import wintypes
    if _WINPOS is None:
        class WINDOWPOS(ctypes.Structure):
            _fields_ = [("hwnd", wintypes.HWND), ("hwndInsertAfter", wintypes.HWND),
                        ("x", ctypes.c_int), ("y", ctypes.c_int),
                        ("cx", ctypes.c_int), ("cy", ctypes.c_int),
                        ("flags", ctypes.c_uint)]
        _WINPOS = WINDOWPOS
    msg = wintypes.MSG.from_address(msg_ptr)
    if msg.message != 0x0046:          # WM_WINDOWPOSCHANGING
        return
    wp = _WINPOS.from_address(msg.lParam)
    if not wp.flags & 0x0004:          # SWP_NOZORDER not set: a z-order change
        # Just above the desktop, never under it (that would hide it).
        slot = _desktop_slot_cached(msg.hWnd)
        wp.hwndInsertAfter = wintypes.HWND(slot)
        wp.flags |= 0x0010             # SWP_NOACTIVATE


_SLOT = [0.0, 1]


def _desktop_slot_cached(hwnd):
    """desktop_slot(), looked up at most twice a second."""
    now = time.time()
    if now - _SLOT[0] > 0.5:
        try:
            from win.desktop_parent import desktop_slot
            s = desktop_slot(hwnd)
            _SLOT[1] = int(s) if s else 1
        except Exception:
            _SLOT[1] = 1
        _SLOT[0] = now
    return _SLOT[1]


def open_link(url):
    """Open a meeting link in the browser or its app."""
    if not url:
        return
    try:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))
    except Exception:
        pass


def _refresh_timezone():
    """Read the computer's time zone again. True when it changed.

    Python keeps the time zone it saw at start, so after a flight (or a
    change in Settings) the clock and events would stay in the old zone.
    """
    def offset():
        try:
            return datetime.datetime.now().astimezone().utcoffset()
        except Exception:
            return None
    before = offset()
    try:
        if hasattr(time, "tzset"):          # macOS / Linux
            time.tzset()
        elif sys.platform == "win32":       # the C runtime caches it too
            import ctypes
            ctypes.cdll.ucrtbase._tzset()
    except Exception:
        return False
    return offset() != before


def _is_network_error(exc):
    """True for "no connection" errors, not for a wrong address or sign-in."""
    import socket
    import urllib.error
    if isinstance(exc, urllib.error.HTTPError):
        return False
    if isinstance(exc, (urllib.error.URLError, socket.timeout,
                        ConnectionError, TimeoutError)):
        return True
    name = type(exc).__name__
    if name in ("TransportError", "ServerNotFoundError", "SSLError"):
        return True
    text = str(exc).lower()
    return any(k in text for k in ("timed out", "getaddrinfo", "name resolution",
                                   "network is unreachable", "connection"))


def _readable_ink(color):
    """Dark ink on a bright colour, white ink on a dark one."""
    return QColor("#0f1219") if _lum(color) > 150 else QColor("#ffffff")


class ScreenEyedropper(QDialog):
    """Full-screen frozen screenshot; click a pixel to pick its colour."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.color = None
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool)
        self.setCursor(Qt.CursorShape.CrossCursor)
        geo = self._virtual_geometry()
        self._pixmap = self._grab_all(geo)
        self.setGeometry(geo)

    def _virtual_geometry(self):
        rects = [s.geometry() for s in QApplication.screens()]
        left = min(r.left() for r in rects)
        top = min(r.top() for r in rects)
        right = max(r.right() for r in rects)
        bottom = max(r.bottom() for r in rects)
        return QRect(left, top, right - left + 1, bottom - top + 1)

    def _grab_all(self, geo):
        pm = QPixmap(geo.size())
        pm.fill(Qt.GlobalColor.black)
        painter = QPainter(pm)
        for s in QApplication.screens():
            g = s.geometry()
            shot = s.grabWindow(0)
            painter.drawPixmap(g.left() - geo.left(), g.top() - geo.top(), shot)
        painter.end()
        return pm

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._pixmap)

    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        img = self._pixmap.toImage()
        if 0 <= pos.x() < img.width() and 0 <= pos.y() < img.height():
            self.color = img.pixelColor(pos.x(), pos.y())
        self.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
        else:
            super().keyPressEvent(event)


class DayDetailDialog(QDialog):
    """Fill in one day: add, edit, finish and delete tasks."""

    def __init__(self, parent, date_str, cfg):
        super().__init__(parent)
        self.date_str = date_str
        self.cfg = cfg
        self._loading = False
        self.setWindowTitle("Tasks")
        self.setMinimumSize(540, 480)
        self.setStyleSheet(settings_qss(cfg.get("accent", "#5b8cff"),
                                        dark=bool(cfg.get("dark_mode"))))

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        try:
            d = datetime.date.fromisoformat(date_str)
            nice = f"{d.strftime('%A')}, {d.day} {MONTHS[d.month - 1]} {d.year}"
        except Exception:
            nice = date_str
        head = QVBoxLayout()
        head.setSpacing(3)
        title = QLabel(_upper(cfg, nice))
        title.setObjectName("DayTitle")
        self.sub = QLabel("")
        self.sub.setObjectName("DaySubtitle")
        head.addWidget(title)
        head.addWidget(self.sub)
        root.addLayout(head)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search this day")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._refresh)
        root.addWidget(self.search)

        self.listw = QListWidget()
        self.listw.itemChanged.connect(self._item_changed)
        self.listw.itemSelectionChanged.connect(self._load_selected)
        root.addWidget(self.listw, 1)

        editor = QFrame()
        editor.setObjectName("Card")
        ev = QVBoxLayout(editor)
        ev.setContentsMargins(14, 12, 14, 12)
        ev.setSpacing(10)
        hint = QLabel("New task")
        hint.setObjectName("Hint")
        ev.addWidget(hint)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Task title")
        self.title.returnPressed.connect(self._add)
        row.addWidget(self.title, 1)
        self.time = QLineEdit()
        self.time.setPlaceholderText("HH:MM")
        self.time.setFixedWidth(78)
        row.addWidget(self.time)
        self.color = QComboBox()
        self.color.setFixedWidth(64)
        self.color.setToolTip("Task colour")
        for c in cfg.get("task_colors") or ["#5b8cff"]:
            self.color.addItem(_swatch_icon(c), "", c)
        row.addWidget(self.color)
        add = QPushButton("Add")
        add.setObjectName("Primary")
        add.clicked.connect(self._add)
        row.addWidget(add)
        ev.addLayout(row)
        root.addWidget(editor)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        upd = QPushButton("Update selected")
        upd.clicked.connect(self._update)
        delb = QPushButton("Delete selected")
        delb.setObjectName("Danger")
        delb.clicked.connect(self._del)
        btns.addWidget(upd)
        btns.addWidget(delb)
        # Online meetings from a synced calendar can be joined from here.
        self.join = QPushButton("Join meeting")
        self.join.setVisible(False)
        self.join.clicked.connect(self._join)
        btns.addWidget(self.join)
        btns.addStretch(1)
        # Every change is saved as it happens, so one button closes the window.
        close = QPushButton("Done")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        btns.addWidget(close)
        root.addLayout(btns)
        self._refresh()

    def _matches(self):
        """The tasks to show, each with its place in the full list."""
        tasks = tasks_for(self.date_str)
        query = (self.search.text() or "").strip().lower() if hasattr(self, "search") else ""
        found = []
        for i, t in enumerate(tasks):
            text = (str(t.get("title", "")) + " " + str(t.get("time", ""))).lower()
            if not query or query in text:
                found.append((i, t))
        return tasks, found

    def _refresh(self):
        self._loading = True
        self.listw.clear()
        all_tasks, found = self._matches()
        for i, t in found:
            txt = t.get("title", "")
            if t.get("time"):
                txt = f"{t['time']}   {txt}"
                if t.get("end"):
                    txt = f"{t['time']}–{t['end']}   {t.get('title', '')}"
            item = QListWidgetItem(txt)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if t.get("done")
                               else Qt.CheckState.Unchecked)
            item.setIcon(_swatch_icon(t.get("color") or self.cfg.get("accent")))
            # Keep the place in the full list, so a search cannot mix up tasks.
            item.setData(Qt.ItemDataRole.UserRole, i)
            # ...and the task itself, in case a sync moves it meanwhile.
            item.setData(Qt.ItemDataRole.UserRole + 1,
                         {"time": t.get("time", ""), "title": t.get("title", "")})
            if t.get("source"):
                item.setToolTip("From: " + str(t.get("source")))
            self.listw.addItem(item)
        self._loading = False
        done = sum(1 for t in all_tasks if t.get("done"))
        n = len(all_tasks)
        text = f"{n} task{'' if n == 1 else 's'}  \u00b7  {done} done"
        if len(found) != n:
            text += f"  \u00b7  {len(found)} shown"
        self.sub.setText(text)

    def _index_of(self, row):
        """The place in the full task list for a shown row."""
        item = self.listw.item(row)
        if item is None:
            return None
        idx = item.data(Qt.ItemDataRole.UserRole)
        return idx if isinstance(idx, int) else row

    def _expect_of(self, row):
        """The task as shown in a row (time and title), or None."""
        item = self.listw.item(row)
        if item is None:
            return None
        t = item.data(Qt.ItemDataRole.UserRole + 1)
        return t if isinstance(t, dict) else None

    def _item_changed(self, item):
        if self._loading:
            return
        idx = self._index_of(self.listw.row(item))
        if idx is None:
            return
        update_task(self.date_str, idx,
                    expect=self._expect_of(self.listw.row(item)),
                    done=(item.checkState() == Qt.CheckState.Checked))
        done = sum(1 for i in range(self.listw.count())
                   if self.listw.item(i).checkState() == Qt.CheckState.Checked)
        n = self.listw.count()
        self.sub.setText(f"{n} task{'' if n == 1 else 's'}  \u00b7  {done} done")

    def _load_selected(self):
        if self._loading:
            return
        idx = self._index_of(self.listw.currentRow())
        tasks = tasks_for(self.date_str)
        if idx is not None and 0 <= idx < len(tasks):
            t = tasks[idx]
            self.title.setText(t.get("title", ""))
            self.time.setText(t.get("time", ""))
            idx = self.color.findData(t.get("color", self.cfg.get("accent")))
            if idx < 0:
                self.color.addItem(_swatch_icon(t.get("color")), "", t.get("color"))
                idx = self.color.count() - 1
            self.color.setCurrentIndex(idx)
            self._link = t.get("link") or ""
            self.join.setVisible(bool(self._link))

    def _join(self):
        open_link(getattr(self, "_link", ""))

    def _add(self):
        title = self.title.text().strip()
        if not title:
            return
        add_task(self.date_str, {"title": title,
                                 "color": self.color.currentData() or self.cfg.get("accent"),
                                 "time": self.time.text().strip(),
                                 "done": False})
        self.title.clear()
        self.time.clear()
        self._refresh()

    def _update(self):
        idx = self._index_of(self.listw.currentRow())
        title = self.title.text().strip()
        if idx is None or not title:
            return
        update_task(self.date_str, idx,
                    expect=self._expect_of(self.listw.currentRow()),
                    title=title,
                    time=self.time.text().strip(),
                    color=self.color.currentData() or self.cfg.get("accent"))
        self._refresh()

    def _del(self):
        idx = self._index_of(self.listw.currentRow())
        if idx is not None:
            delete_task(self.date_str, idx,
                        expect=self._expect_of(self.listw.currentRow()))
            self._refresh()


# Minutes before a meeting that its Join button appears.
JOIN_EARLY_MIN = 10


def _at(day, hhmm):
    """datetime for "HH:MM" on a day, or None."""
    tm = (hhmm or "").strip()
    if len(tm) < 4 or ":" not in tm:
        return None
    try:
        hh, mm = (int(x) for x in tm.split(":")[:2])
    except ValueError:
        return None
    if not (0 <= hh < 24 and 0 <= mm < 60):
        return None
    return datetime.datetime.combine(day, datetime.time(hh, mm))


def time_label(hhmm, cfg):
    """A task time the way the clock shows time (24-hour or 12-hour)."""
    at = _at(datetime.date.today(), hhmm)
    if at is None:
        return (hhmm or "").strip()
    if cfg.get("clock_24h", True):
        return at.strftime("%H:%M")
    return at.strftime("%I:%M %p").lstrip("0").replace("AM", "am").replace("PM", "pm")


def _draw_weather_icon(p, rect, condition, style, color):
    """A small minimalist weather icon, in one of a few styles."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cx = rect.center().x()
    cy = rect.center().y()
    r = min(rect.width(), rect.height()) / 2.0 - 1.0
    soft = style in ("soft", "filled", "duotone")
    outline = (style == "outline")
    bold = (style == "bold")
    glass = (style == "glass")
    pen_w = 2.4 if bold else (1.6 if style == "minimal" else 2.0)
    pen = QPen(color, pen_w)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    if glass:
        p.setBrush(_alpha(color, 0.10))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setBrush(Qt.BrushStyle.NoBrush)
    if soft:
        p.setBrush(_alpha(color, 0.22))
    else:
        p.setBrush(Qt.BrushStyle.NoBrush)

    def sun(cx, cy, rr, rays=True):
        if soft:
            p.setBrush(_alpha(color, 0.35))
        p.drawEllipse(QPointF(cx, cy), rr * 0.42, rr * 0.42)
        if rays:
            p.setBrush(Qt.BrushStyle.NoBrush)
            for i in range(8):
                import math
                a = i * (math.pi / 4)
                x1 = cx + math.cos(a) * rr * 0.62
                y1 = cy + math.sin(a) * rr * 0.62
                x2 = cx + math.cos(a) * rr * 0.95
                y2 = cy + math.sin(a) * rr * 0.95
                p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def cloud(cx, cy, rr, filled=False):
        # Three overlapping circles forming a cloud.
        rr2 = rr * 0.45
        centers = ((cx - rr * 0.35, cy), (cx, cy - rr * 0.12), (cx + rr * 0.35, cy))
        path = QPainterPath()
        for (ccx, ccy) in centers:
            path.addEllipse(QPointF(ccx, ccy), rr2, rr2 * 0.85)
        if soft or filled:
            p.setBrush(_alpha(color, 0.28 if soft else 0.18))
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    cond = condition or "cloudy"
    if cond == "clear":
        sun(cx, cy, r)
    elif cond == "partly":
        sun(cx - r * 0.25, cy - r * 0.25, r * 0.75)
        p.setBrush(Qt.BrushStyle.NoBrush)
        cloud(cx + r * 0.15, cy + r * 0.2, r * 0.85, filled=(style in ("soft", "filled", "duotone")))
    elif cond == "cloudy" or cond == "fog":
        cloud(cx, cy, r, filled=(style in ("soft", "filled", "duotone")))
        if cond == "fog":
            p.setBrush(Qt.BrushStyle.NoBrush)
            for i in range(3):
                yl = cy + r * 0.1 + i * (r * 0.22)
                p.drawLine(QPointF(cx - r * 0.7, yl), QPointF(cx + r * 0.7, yl))
    elif cond == "rain":
        cloud(cx, cy - r * 0.15, r * 0.85, filled=(style in ("soft", "filled", "duotone")))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(3):
            x = cx - r * 0.4 + i * (r * 0.4)
            p.drawLine(QPointF(x, cy + r * 0.35), QPointF(x - r * 0.12, cy + r * 0.75))
    elif cond == "snow":
        cloud(cx, cy - r * 0.15, r * 0.85, filled=(style in ("soft", "filled", "duotone")))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(3):
            x = cx - r * 0.4 + i * (r * 0.4)
            y = cy + r * 0.55
            p.drawEllipse(QPointF(x, y), 1.3, 1.3)
    elif cond == "storm":
        cloud(cx, cy - r * 0.2, r * 0.85, filled=(style in ("soft", "filled", "duotone")))
        # lightning bolt
        p.setBrush(Qt.BrushStyle.NoBrush)
        pts = [QPointF(cx - r * 0.05, cy + r * 0.2),
               QPointF(cx + r * 0.25, cy + r * 0.2),
               QPointF(cx - r * 0.05, cy + r * 0.55),
               QPointF(cx + r * 0.15, cy + r * 0.55),
               QPointF(cx - r * 0.2, cy + r * 0.85)]
        for i in range(len(pts) - 1):
            p.drawLine(pts[i], pts[i + 1])
    p.restore()


class Overlay(QWidget):
    """The calendar on the desktop.

    preview=True builds a still copy for the Settings window: no window
    flags, no timers, no sync. It is only drawn with render().
    """

    weather_ready = pyqtSignal(object)

    def __init__(self, desktop_mode=True, preview=False):
        super().__init__()
        self.preview = preview
        self.cfg = load_config()
        self.now = datetime.datetime.now()
        self.view_year = self.now.year
        self.view_month = self.now.month
        self.edit_mode = False
        self.edit_mode_callback = None
        self.layout_callback = None
        self.desktop_mode = desktop_mode
        self.layout_mode = self.cfg.get("layout", "corner")
        self.status_callback = None
        self.sync_status = ""
        self._dragging_window = False
        self._drag_offset = QPoint()
        self._dragging_clock = False
        self._clock_drag_start = QPoint()
        self._weather_offset = self._weather_offset_for(
            self.layout_mode, self.cfg.get("view", "month"))
        self._weather_card_rect = None
        self._weather_close_rect = None
        self._clock_close_rect = None
        self._clock_resize_rect = None
        self._weather_resize_rect = None
        self._title_resize_rect = None
        self._weather_card_size = (120, 60)
        # While the clock is dragged the rest is drawn once into _drag_cache,
        # so each move only redraws the clock (smooth, even full screen).
        self._drag_cache = None
        self._clock_snap = None       # name of the spot the clock snapped to
        self._clock_guide = None      # QRect of the nearest snap spot
        self._drag_piece = None       # "clock" or "title" while one is dragged
        self._resizing_piece = None   # piece being resized
        self._resize_start_rect = None
        self._resize_start_diag = 1.0
        self._resize_start_scale = 1.0
        self._title_text = ("", "")   # month title and year, as last drawn
        self._hide_title = False
        self._clock_offset = self._clock_offset_for(
            self.layout_mode, self.cfg.get("view", "month"))
        self._weather_offset = self._weather_offset_for(
            self.layout_mode, self.cfg.get("view", "month"))
        self._window_offset = self.cfg.get("window_pos")
        self._press_pos = None
        self._press_global = None
        self._faded = False
        self._anim = None
        self._last_status = None
        self._last_minute = None
        self.week_anchor = datetime.date.today()
        self._on_desktop = False
        self._user_hidden = False
        self._quiet_until = 0.0
        self._dialog_open = False
        self._mouse_inside = False
        self._ink_at = 0.0
        self._hover_date = None
        self._hover_button = None
        self._tasks = None
        self.popup_hidden_at = 0.0
        self.setMouseTracking(True)
        # Hover pop: each day grows a little under the cursor and settles
        # back when it leaves. _pop holds each day's amount (0 to 1).
        self._pop = {}
        # View-only: clicks pass through to the desktop and apps behind,
        # except over the calendar's own buttons (Join, Sync now, arrows).
        self._click_through = False
        self._through_now = False
        self._sync_rect = None
        self._pop_timer = QTimer(self)
        self._pop_timer.setInterval(16)
        self._pop_timer.timeout.connect(self._step_pop)
        # In view-only the calendar lets the mouse through, so it gets no
        # mouse moves: watch the cursor, only to wake its buttons when the
        # cursor comes near them. Slow when far away, quick when close, and
        # off entirely in edit mode (mouse moves arrive then).
        self._cursor_last = None
        self._cursor_idle = 0
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setInterval(300)
        self._cursor_timer.timeout.connect(self._poll_cursor)
        if preview:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            return
        self._setup_window()
        self._apply_layout(initial=True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        self._desk_timer = QTimer(self)
        self._desk_timer.timeout.connect(self._keep_on_desktop)
        self._desk_timer.start(2000)
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._sync_all)
        self._sync_timer.start(self.cfg.get("sync_interval_minutes", 15) * 60 * 1000)
        QTimer.singleShot(2000, self._sync_all)
        # Weather: fetched in the background, refreshed every half hour.
        self.weather_ready.connect(self._on_weather_ready)
        self._weather_timer = QTimer(self)
        self._weather_timer.timeout.connect(self._refresh_weather)
        self._weather_timer.start(30 * 60 * 1000)
        QTimer.singleShot(5000, self._refresh_weather)
        # Follow resolution, scaling, taskbar and monitor changes.
        self._screen_area = QRect(self._screen().availableGeometry())
        self._screen_timer = QTimer(self)
        self._screen_timer.setSingleShot(True)
        self._screen_timer.timeout.connect(self._screens_changed)
        app = QApplication.instance()
        app.screenAdded.connect(self._watch_screen)
        app.screenRemoved.connect(lambda _s: self._screen_timer.start(600))
        for s in QApplication.screens():
            self._watch_screen(s)
        self.update()

    # ---- window setup ----
    def _setup_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        if sys.platform == "darwin":
            # A Tool window hides whenever another app is in front on macOS.
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)

    def _mac_level(self):
        """macOS: desktop level, or the normal level while it must be used."""
        if sys.platform != "darwin" or self.preview:
            return
        try:
            from macos.desktop import set_level
            set_level(self, self.layout_mode in ("corner", "fullwall")
                      and self._desktop_only())
        except Exception:
            pass

    def _screen(self):
        screens = QApplication.screens()
        idx = self.cfg.get("screen_index", 0) or 0
        if 0 <= idx < len(screens):
            return screens[idx]
        return QApplication.primaryScreen()

    def _watch_screen(self, screen):
        later = lambda *_a: self._screen_timer.start(600)
        screen.geometryChanged.connect(later)
        screen.availableGeometryChanged.connect(later)
        screen.logicalDotsPerInchChanged.connect(later)
        self._screen_timer.start(600)

    def _screens_changed(self):
        """The resolution, scaling, taskbar or monitors changed: fit again.

        Full wallpaper takes the new size. The corner widget keeps its place
        relative to the screen (a widget in the top-right corner stays in the
        top-right corner) and stays fully on screen. Colours are read again,
        because the wallpaper is scaled differently now.
        """
        new = QRect(self._screen().availableGeometry())
        old = self._screen_area
        self._screen_area = new
        if self.layout_mode == "fullwall":
            if self.isVisible():
                self.setGeometry(self._wall_rect())
                self._drop_to_bottom()
        elif self.layout_mode == "corner" and self.isVisible():
            w, h = self.width(), self.height()
            if old is not None and old.isValid() and old != new:
                free_x = max(1, old.width() - w)
                free_y = max(1, old.height() - h)
                fx = min(1.0, max(0.0, (self.x() - old.x()) / free_x))
                fy = min(1.0, max(0.0, (self.y() - old.y()) / free_y))
                self.move(int(new.x() + fx * max(0, new.width() - w)),
                          int(new.y() + fy * max(0, new.height() - h)))
            self._clamp_to_screen()
            if self._window_offset:
                self._window_offset = [self.x(), self.y()]
                self.cfg["window_pos"] = [self.x(), self.y()]
                save_config(self.cfg)
            self._drop_to_bottom()
        self._tasks = None
        QTimer.singleShot(400, self._sample_ink)
        self.update()

    def _wall_rect(self):
        """Full wallpaper size: the screen minus the taskbar / dock."""
        return self._screen().availableGeometry()

    def _clamp_to_screen(self):
        """Keep the whole corner widget on the screen it sits on."""
        if self.layout_mode != "corner":
            return
        screen = QApplication.screenAt(self.frameGeometry().center()) or self._screen()
        g = screen.availableGeometry()
        w, h = self.width(), self.height()
        x = max(g.left(), min(self.x(), g.right() - w + 1))
        y = max(g.top(), min(self.y(), g.bottom() - h + 1))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def _drop_to_bottom(self):
        """Send the widget behind every app at once, without a delay."""
        if sys.platform == "darwin":
            self._mac_level()
            return
        if sys.platform != "win32" or self.layout_mode not in ("corner", "fullwall"):
            return
        if not self._desktop_only() or self._dialog_open:
            return
        if self._dragging_window or self._press_global is not None:
            return
        self._settle_layer()

    def _settle_layer(self):
        """Send the window behind other apps, and below the icons if asked.

        A normal window cannot go under the desktop icons: Windows pins its
        shell windows at the very bottom. The only place below the icons is
        the wallpaper layer itself, so the window becomes a child of that
        WorkerW window. It draws over the wallpaper and under the icons.
        """
        try:
            from win.desktop_parent import (detach_from_desktop,
                                            is_on_desktop_layer,
                                            keep_at_bottom, keep_on_wallpaper,
                                            parent_to_desktop)
        except Exception:
            return
        hwnd = int(self.winId())
        if (self.layout_mode == "fullwall" and self.cfg.get("keep_icons_on_top")
                and not self.edit_mode):
            if not is_on_desktop_layer(hwnd):
                parent_to_desktop(hwnd)
            else:
                keep_on_wallpaper(hwnd)
            return
        if is_on_desktop_layer(hwnd):
            detach_from_desktop(hwnd)
        keep_at_bottom(hwnd)

    def _apply_layout(self, initial=False):
        mode = self.layout_mode
        # Always check: the shell has many desktop layers, and a window that
        # stays in any of them cannot be clicked or dragged.
        if mode != "fullwall":
            self._detach_desktop()
        if mode == "fullwall":
            self._update_input()
            # The work area, not true full screen: a full-screen window
            # covers the taskbar (and on macOS opens a new Space).
            self.showNormal()
            self.setGeometry(self._wall_rect())
            self._drop_to_bottom()
            for _ms in (60, 200, 600, 1200):
                QTimer.singleShot(_ms, self._drop_to_bottom)
        elif mode == "corner":
            self._update_input()
            self.setWindowOpacity(self._full_opacity())
            self.showNormal()
            self._detach_desktop()
            self.resize(*(900, 560) if self.cfg.get("view", "month") == "week"
                         else (500, 560))
            if self._window_offset:
                self.move(self._window_offset[0], self._window_offset[1])
            else:
                geo = self._screen().availableGeometry()
                self.move(geo.right() - 520, geo.top() + 24)
            # A wider week view (or a smaller screen) must not hang off the
            # edge: slide it back so all of it shows.
            self._clamp_to_screen()
            self.show()
            # Drop behind other windows straight away, then repeat while the
            # window settles. Without this it floats on top until the desktop
            # is clicked.
            self._drop_to_bottom()
            for _ms in (40, 120, 300, 700, 1400):
                QTimer.singleShot(_ms, self._drop_to_bottom)
        elif mode == "tray":
            self._detach_desktop()
            self.hide()
        QTimer.singleShot(350, self._sample_ink)

    def _sample_ink(self):
        """Read the wallpaper under the calendar and keep colours that oppose it.

        Stores live values (never saved): _auto_dark, _auto_ink, _auto_accent
        and _auto_tint. The drawing code decides which of them to use.
        """
        self._ink_at = time.time()
        try:
            from ui.wallpaper import analyze
            pal = analyze(self.frameGeometry(), self._screen())
        except Exception:
            pal = None
        if not pal:
            return
        new = {"_auto_dark": pal["dark"], "_auto_ink": pal["ink"],
               "_auto_accent": pal["accent"], "_auto_tint": pal["tint"]}
        if any(self.cfg.get(k) != v for k, v in new.items()):
            self.cfg.update(new)
            self.update()

    sample_wallpaper = _sample_ink

    def _on_weather_ready(self, w):
        """Apply weather fetched on a background thread (runs on main thread)."""
        if isinstance(w, dict):
            self.cfg["_weather"] = w
        self.update()

    def _refresh_weather(self):
        """Fetch weather in the background and store it for painting."""
        if not self.cfg.get("show_weather", True):
            return

        def work():
            try:
                from integrations.weather import get_location, get_weather
                lat = self.cfg.get("weather_lat")
                lon = self.cfg.get("weather_lon")
                if lat is None or lon is None:
                    lat, lon = get_location()
                    if lat is not None:
                        self.cfg["weather_lat"] = lat
                        self.cfg["weather_lon"] = lon
                        try:
                            save_config(self.cfg)
                        except Exception:
                            pass
                w = get_weather(lat, lon)
                try:
                    self.weather_ready.emit(w)
                except Exception:
                    pass
            except Exception:
                pass

        import threading
        threading.Thread(target=work, daemon=True).start()

    def _detach_desktop(self):
        """Put the window back as a normal window above the desktop."""
        self._on_desktop = False
        if sys.platform != "win32":
            return
        try:
            from win.desktop_parent import detach_from_desktop, is_on_desktop_layer
            hwnd = int(self.winId())
            if is_on_desktop_layer(hwnd):
                detach_from_desktop(hwnd)
        except Exception:
            pass

    def _clock_key(self, layout=None, view=None):
        layout = layout or self.layout_mode
        view = view or self.cfg.get("view", "month")
        return str(layout) + ":" + str(view)

    def _clock_offset_for(self, layout, view):
        positions = self.cfg.get("clock_positions")
        if isinstance(positions, dict):
            val = positions.get(str(layout) + ":" + str(view))
            if isinstance(val, (list, tuple)) and len(val) == 2:
                try:
                    return [int(val[0]), int(val[1])]
                except (TypeError, ValueError):
                    pass
        legacy = self.cfg.get("clock_pos")
        if isinstance(legacy, (list, tuple)) and len(legacy) == 2:
            try:
                return [int(legacy[0]), int(legacy[1])]
            except (TypeError, ValueError):
                pass
                # Default: time and date on the top right.
        pad = 56 if layout == "fullwall" else 26
        return [99999, pad - 4]

    def _weather_offset_for(self, layout, view=None):
        """Top-left home for the weather card, unless dragged elsewhere."""
        val = self.cfg.get("weather_pos")
        if isinstance(val, (list, tuple)) and len(val) == 2:
            try:
                return [int(val[0]), int(val[1])]
            except (TypeError, ValueError):
                pass
        pad = 56 if layout == "fullwall" else 26
        return [pad, pad - 4]

    def set_layout(self, mode):
        if mode == self.layout_mode:
            return
        self.layout_mode = mode
        self.cfg["layout"] = mode
        save_config(self.cfg)
        self.apply_settings(self.cfg)
        if self.layout_callback is not None:
            try:
                self.layout_callback(mode)
            except Exception:
                pass

    def apply_settings(self, cfg=None):
        """Use a saved settings dict at once: layout, colours, timers."""
        if cfg is not None and cfg is not self.cfg:
            # Keep the live wallpaper colours, so nothing flickers.
            live = {k: v for k, v in self.cfg.items() if str(k).startswith("_")}
            self.cfg = cfg
            for k, v in live.items():
                self.cfg.setdefault(k, v)
        self.layout_mode = self.cfg.get("layout", "corner")
        self._clock_offset = self._clock_offset_for(
            self.layout_mode, self.cfg.get("view", "month"))
        self._weather_offset = self._weather_offset_for(
            self.layout_mode, self.cfg.get("view", "month"))
        self._window_offset = self.cfg.get("window_pos")
        self._sync_timer.start(max(1, int(self.cfg.get("sync_interval_minutes", 15))) * 60 * 1000)
        if self.layout_mode in ("fullwall", "corner"):
            self._update_input()
            self._apply_layout()
        elif self.layout_mode == "tray":
            self._detach_desktop()
            self.hide()
        if self.layout_mode == "corner":
            self._drop_to_bottom()
        self._faded = False
        self._user_hidden = False
        if self.layout_callback is not None:
            try:
                self.layout_callback(self.layout_mode)
            except Exception:
                pass
        if self.layout_mode != "tray":
            self.apply_opacity()
        QTimer.singleShot(250, self._sample_ink)
        for _ms in (900, 2500):
            QTimer.singleShot(_ms, self._ensure_visible)
        self.update()

    def _ensure_visible(self):
        """After a layout switch, make sure the calendar can actually be seen.

        Switching between full wallpaper and corner moves the window on and
        off the wallpaper layer. If anything went wrong on the way (left in
        the wallpaper layer, hidden, see-through, off screen), put it right.
        """
        if self.preview or self.layout_mode not in ("corner", "fullwall"):
            return
        if self._user_hidden:
            return
        if self.layout_mode == "corner":
            if sys.platform == "win32":
                try:
                    from win.desktop_parent import is_on_desktop_layer
                    if is_on_desktop_layer(int(self.winId())):
                        self._detach_desktop()
                except Exception:
                    pass
            if not self.isVisible():
                self.show()
            if self._anim is None or self._anim.state() != self._anim.State.Running:
                self.setWindowOpacity(self._full_opacity())
            self._clamp_to_screen()
        else:
            if not self.isVisible():
                self.show()
            if self.geometry() != self._wall_rect():
                self.setGeometry(self._wall_rect())
            if self.windowOpacity() < 0.05:
                self.apply_opacity()
        self._drop_to_bottom()
        self.update()

    def _full_opacity(self):
        """How see-through the whole calendar is (Settings > Appearance)."""
        try:
            value = float(self.cfg.get("calendar_opacity", 1.0))
        except (TypeError, ValueError):
            value = 1.0
        return max(0.2, min(1.0, value))

    def apply_opacity(self):
        """Use the opacity setting now. Full wallpaper in view-only mode is a
        little more see-through, so the desktop icons show."""
        if self.preview:
            return
        if self._anim is not None and self._anim.state() == self._anim.State.Running:
            self._anim.setEndValue(self._target_opacity())
            return
        self.setWindowOpacity(self._target_opacity())

    def _target_opacity(self):
        """View-only is a little more see-through, so what is behind shows."""
        full = self._full_opacity()
        if self._wants_click_through():
            return 0.6 * full
        return full

    def _wants_click_through(self):
        return (self.layout_mode in ("corner", "fullwall") and not self.edit_mode
                and not self.preview and not getattr(self, "_peeking", False))

    def _set_input(self, through):
        """Let clicks pass to what is behind (True) or reach us (False).

        Qt's WA_TransparentForMouseEvents alone does not change the native
        window, so the system style is set too: WS_EX_TRANSPARENT on Windows,
        ignoresMouseEvents on macOS.
        """
        through = bool(through)
        self._through_now = through
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, through)
        if self.preview:
            return
        if sys.platform == "win32":
            self._win_through(through)
        elif sys.platform == "darwin":
            try:
                from macos.desktop import set_click_through
                set_click_through(self, through)
            except Exception:
                pass

    def _win_through(self, through):
        try:
            import ctypes
            user32 = ctypes.windll.user32
            user32.GetWindowLongW.restype = ctypes.c_long
            h = int(self.winId())
            ex = user32.GetWindowLongW(h, -20)            # GWL_EXSTYLE
            if not ex & 0x80000:
                # WS_EX_TRANSPARENT only passes clicks on a layered window,
                # and making one layered here would hide it: leave it alone.
                return
            new = (ex | 0x20) if through else (ex & ~0x20)
            if new != ex:
                user32.SetWindowLongW(h, -20, new)
        except Exception:
            pass

    def _update_input(self):
        """Apply edit mode / view-only to how the calendar takes clicks."""
        self._click_through = self._wants_click_through()
        self._set_input(self._click_through and not self._cursor_on_button())
        if self._click_through and not self.preview:
            # Hover pops are for edit mode only.
            self._set_hover_date(None)
            self._cursor_last = None
            if not self._cursor_timer.isActive():
                self._cursor_timer.start()
        else:
            self._cursor_timer.stop()

    def _cursor_on_button(self):
        """True when the cursor is over one of the calendar's buttons and
        nothing else (another app) covers that spot."""
        try:
            from PyQt6.QtGui import QCursor
            pos = self.mapFromGlobal(QCursor.pos())
            if not self.rect().contains(pos) or self._button_at(pos) is None:
                return False
            return self._cursor_on_desktop()
        except Exception:
            return False

    def set_edit_mode(self, on):
        self.edit_mode = bool(on)
        if self.layout_mode == "fullwall":
            if on:
                # Editable: take the calendar off the wallpaper layer so it sits
                # above the desktop icons and takes clicks on its days.
                self._detach_desktop()
                self._update_input()
                self.setWindowOpacity(self._full_opacity())
                # It stays behind other apps: edits happen only where the
                # calendar itself can be seen and clicked.
                self._drop_to_bottom()
            else:
                # View only: let clicks reach the desktop icons behind it, and
                # make it a little more see-through so they show. In icon mode
                # the calendar goes back on the wallpaper layer, under the icons.
                self._update_input()
                self.setWindowOpacity(self._target_opacity())
                if self.cfg.get("keep_icons_on_top"):
                    self._settle_layer()
        else:
            # Corner: like the full wall, clicks pass through in view-only.
            # Tray pop-up: always takes clicks.
            self._update_input()
            if not (self._anim is not None
                    and self._anim.state() == self._anim.State.Running):
                self.setWindowOpacity(self._target_opacity())
        self._mac_level()
        if self.edit_mode_callback is not None:
            try:
                self.edit_mode_callback(self.edit_mode)
            except Exception:
                pass
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == "darwin":
            QTimer.singleShot(0, self._mac_level)
        if self.layout_mode == "fullwall":
            QTimer.singleShot(0, self._show_fullwall)
        if self.cfg.get("fade_in", True) and not self._faded and self.layout_mode != "fullwall":
            self._faded = True
            self.setWindowOpacity(0.0)
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(220)
            anim.setStartValue(0.0)
            anim.setEndValue(self._target_opacity())
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.start()
            self._anim = anim

    # ---- desktop staying ----
    def _desktop_only(self):
        # While "Show calendar" has brought it to the front, it is not pinned
        # to the desktop: nothing pushes it back under other apps.
        if getattr(self, "_peeking", False):
            return False
        return bool(self.cfg.get("desktop_only", True))

    # ---- "Show calendar": bring it in front until the user looks away ----
    def _peek(self):
        """Bring the desktop calendar in front of other apps for a moment.

        It stays there until another app or the desktop is clicked (or Esc),
        then goes back behind everything, as before.
        """
        self._peeking = True
        self._peek_started = time.time()
        self._update_input()
        self._detach_desktop()
        self._unminimize(drop=False)
        self.show()
        # Readable over other apps, also in view-only mode.
        self.setWindowOpacity(self._full_opacity())
        self._mac_level()
        self.raise_()
        self.activateWindow()
        self._peek_fg_start = _foreground_window()
        self._peek_had_focus = False
        _force_front(self)
        # Esc must work even when the system kept the keyboard on another app
        # (Windows often does: a window may not take the focus by itself).
        _esc_hotkey(self, True)
        self.update()
        if not hasattr(self, "_peek_timer"):
            self._peek_timer = QTimer(self)
            self._peek_timer.setInterval(400)
            self._peek_timer.timeout.connect(self._check_peek)
        self._peek_timer.start()

    def _check_peek(self):
        """End the peek once the calendar is no longer the active window."""
        if not getattr(self, "_peeking", False):
            self._peek_timer.stop()
            return
        if self._dialog_open:
            return
        # Give Windows / macOS a moment to hand it the focus first.
        if time.time() - self._peek_started < 1.0:
            return
        if sys.platform == "win32":
            # Qt can believe it is active while Windows kept another app in
            # front, so ask Windows. End when another window takes over; if
            # the calendar never got the focus, when the front window changes.
            fg = _foreground_window()
            if fg == int(self.winId()):
                self._peek_had_focus = True
                return
            if self._peek_had_focus or fg != self._peek_fg_start:
                self._end_peek()
            return
        if not self.isActiveWindow():
            self._end_peek()

    def _end_peek(self):
        if not getattr(self, "_peeking", False):
            return
        self._peeking = False
        _esc_hotkey(self, False)
        try:
            self._peek_timer.stop()
        except Exception:
            pass
        # Back to the desktop look and layer (view-only see-through, under
        # the icons where the system allows it, behind other apps).
        self.set_edit_mode(self.edit_mode)
        self._mac_level()
        self._drop_to_bottom()
        # Hand the keyboard back to the app that had it before.
        if sys.platform == "win32":
            try:
                import ctypes
                u = ctypes.windll.user32
                prev = getattr(self, "_peek_fg_start", 0)
                if (prev and u.IsWindow(prev)
                        and _foreground_window() == int(self.winId())):
                    u.SetForegroundWindow(prev)
            except Exception:
                pass

    def _show_fullwall(self):
        """Full wall: take the whole screen, then stay behind other apps."""
        if self.layout_mode != "fullwall":
            return
        self._detach_desktop()
        self.showNormal()
        self.setGeometry(self._wall_rect())
        self._drop_to_bottom()
        # Keep the view-only look when the calendar opens in that state.
        self.set_edit_mode(self.edit_mode)

    def _keep_on_desktop(self):
        """Full wall: use the wallpaper layer. Corner: stay at the bottom."""
        if not self._desktop_only() or self._user_hidden:
            return
        if not self.isVisible():
            return
        if self._press_global is not None or self._dragging_window:
            return
        if self._dialog_open or time.time() < self._quiet_until:
            return
        if sys.platform == "win32":
            # Always keep it at the bottom. Being at the bottom does not stop
            # clicks; it only stops the widget covering other apps. When the
            # user wants the desktop icons in front, it goes one step lower,
            # just under the icon window.
            self._settle_layer()
            if self.layout_mode == "fullwall" and self.geometry() != self._wall_rect():
                self.setGeometry(self._wall_rect())

    def _tick(self):
        prev = self.now
        self.now = datetime.datetime.now()
        self._watch_clock(prev)
        if self.sync_status and self.sync_status != self._last_status:
            self._last_status = self.sync_status
            self._tasks = None
            self.update()
            if self.status_callback:
                try:
                    self.status_callback(self.sync_status)
                except Exception:
                    pass
        if self.layout_mode == "tray" and not self.isVisible():
            return
        # Look again now and then: the wallpaper may have changed.
        if self.isVisible() and time.time() - self._ink_at > 300:
            self._sample_ink()
        # Redraw once a minute, not every second: the clock shows minutes.
        minute = (self.now.date(), self.now.hour, self.now.minute)
        if minute != self._last_minute:
            self._last_minute = minute
            self._tasks = None
            self.update()

    def _watch_clock(self, prev):
        """Notice sleep / wake, a new day and a new time zone.

        Other desktop calendars are known to keep showing yesterday after the
        night, skip their sync after the lid opens, or keep the old time zone
        after a flight. One check a second covers all of them.
        """
        gap = (self.now - prev).total_seconds()
        jumped = gap > 90 or gap < -60       # slept, or the clock was set
        tz_check = jumped or (self.now.minute % 10 == 0
                              and prev.minute != self.now.minute)
        if tz_check and _refresh_timezone():
            self.now = datetime.datetime.now()
            jumped = True
        if self.now.date() != prev.date():
            self._new_day(prev.date(), self.now.date())
        if jumped:
            # Wi-Fi takes a moment after wake: sync a little later, and
            # restart the interval so two syncs do not run back to back.
            self._tasks = None
            self._sync_retries = 0
            QTimer.singleShot(12000, self._sync_all)
            try:
                self._sync_timer.start()
            except Exception:
                pass
            QTimer.singleShot(2500, self._sample_ink)
            QTimer.singleShot(1500, self._drop_to_bottom)
            self.update()
        # A sync asked for while one ran, or a retry after a network error.
        if not getattr(self, "_sync_running", False):
            due = getattr(self, "_sync_retry_at", 0.0)
            if getattr(self, "_sync_again", False) or (due and time.time() >= due):
                self._sync_again = False
                self._sync_retry_at = 0.0
                self._sync_all()

    def _new_day(self, old, new):
        """Midnight (or a wake on a later day): follow today if it was shown."""
        if (self.view_year, self.view_month) == (old.year, old.month):
            self.view_year, self.view_month = new.year, new.month
        try:
            shown = self._week_days()
        except Exception:
            shown = []
        if old in shown:
            self.week_anchor = new
        self._tasks = None
        self.update()

    def _is_desktop_foreground(self):
        if sys.platform == "win32":
            try:
                from win.desktop_parent import desktop_is_foreground
                return desktop_is_foreground()
            except Exception:
                return True
        return True

    def _set_status(self, text):
        # May be called from a worker thread: only store the text here.
        self.sync_status = text

    def _sync_all(self):
        # One sync at a time: a second one (wake, timer and "Sync now"
        # together) would race the first and could drop events.
        if getattr(self, "_sync_running", False):
            self._sync_again = True
            return
        self._sync_running = True
        self._set_status("Syncing...")
        cfg = self.cfg
        calendars = [c for c in cfg.get("calendars", [])
                     if c.get("enabled", True)]
        dedupe = bool(cfg.get("dedupe_sync", True))

        def worker():
            try:
                run()
            finally:
                self._sync_running = False

        def run():
            errors = []
            offline = False
            # Drop events of removed or turned-off calendars first. Otherwise
            # an event that is in two calendars can be deduped against the
            # copy that is about to be pruned, and vanish until the next sync.
            try:
                prune_sources({calendar_source(c) for c in calendars})
            except Exception:
                pass
            for cal in calendars:
                ctype = (cal.get("type") or "ics").lower()
                value = (cal.get("value") or "").strip()
                src = calendar_source(cal)
                name = cal.get("name") or value or ctype
                try:
                    if ctype == "google":
                        if not g_ok():
                            errors.append(name + ": Google sign-in needed")
                            continue
                        evs = g_fetch(calendar_id=value or "primary",
                                      source=src,
                                      default_color=cal.get("color"))
                    elif ctype == "outlook":
                        from integrations import outlook
                        if not outlook.is_signed_in():
                            errors.append(name + ": Outlook sign-in needed")
                            continue
                        evs = outlook.fetch_events(value, source=src,
                                                   default_color=cal.get("color"))
                    elif ctype == "apple":
                        user = cal.get("apple_user") or ""
                        pwd = cal.get("apple_pass") or ""
                        if not user or not pwd:
                            errors.append(name + ": Apple sign-in needed")
                            continue
                        evs = apple_fetch(user, pwd, value, source=src,
                                          default_color=cal.get("color"))
                    elif value and (os.path.exists(value)
                                   or value.lower().startswith(("http", "webcal"))):
                        evs = parse_ics(value, source=src,
                                        default_color=cal.get("color"))
                    else:
                        errors.append(name + ": address not found")
                        continue
                    merge_external(evs or {}, sources={src}, dedupe=dedupe)
                except Exception as e:
                    errors.append(name + ": " + str(e))
                    offline = offline or _is_network_error(e)
            self._tasks = None
            if errors:
                print("sync error:", "; ".join(errors))
                # Say what is wrong where one cause covers every failure.
                if all(e.endswith("sign-in needed") for e in errors):
                    self._set_status("Sync error: sign in again in Settings")
                elif offline:
                    self._set_status("Sync error: no internet")
                else:
                    self._set_status("Sync error")
                # No network (just woke, Wi-Fi joining): try again soon
                # instead of waiting for the next interval. 1, 3, then 10 min.
                n = getattr(self, "_sync_retries", 0)
                if offline and n < 3:
                    self._sync_retries = n + 1
                    self._sync_retry_at = time.time() + (60, 180, 600)[n]
            else:
                self._sync_retries = 0
                self._set_status("Synced " + datetime.datetime.now().strftime("%H:%M"))

        import threading
        threading.Thread(target=worker, daemon=True).start()

    # ---- geometry ----
    def _full(self):
        return self.layout_mode == "fullwall"

    def _pad(self):
        return 56 if self._full() else 26

    def _cal_rect(self):
        w, h = self.width(), self.height()
        pad = self._pad()
        top = pad
        if self.cfg.get("show_clock", True):
            top += 112 if self._full() else 100
        bottom = h - pad - 16
        return QRectF(pad, top, w - 2 * pad, max(60, bottom - top))

    def _header_rect(self):
        r = self._cal_rect()
        return QRectF(r.x(), r.y(), r.width(), 32)

    def _nav_rects(self):
        """The Today pill and the two round arrow buttons, right of the title."""
        h = self._header_rect()
        size = 28
        right = QRectF(h.right() - size, h.y() + 2, size, size)
        left = QRectF(right.x() - size - 6, right.y(), size, size)
        fm = QFontMetricsF(_body(self.cfg, 9, QFont.Weight.DemiBold, 0.4))
        tw = fm.horizontalAdvance("Today") + 24
        today_r = QRectF(left.x() - 10 - tw, right.y() + 1, tw, size - 2)
        return today_r, left, right

    def _arrow_rects(self):
        _, left, right = self._nav_rects()
        return left, right

    def _weeks(self):
        return month_grid(self.view_year, self.view_month, first_weekday(self.cfg))

    def _grid(self):
        r = self._cal_rect()
        y = r.y() + 66
        rows = max(4, len(self._weeks()))
        cell_w = r.width() / 7.0
        cell_h = (r.bottom() - y) / float(rows)
        return r.x(), y, cell_w, cell_h

    def _cell_rect(self, wi, di):
        x0, y0, cw, ch = self._grid()
        return QRectF(x0 + di * cw, y0 + wi * ch, cw, ch)

    def _all_tasks(self):
        """Every task, read from disk once per redraw cycle, not per cell."""
        if self._tasks is None:
            try:
                from storage import all_tasks
                self._tasks = all_tasks()
            except Exception:
                self._tasks = {}
        return self._tasks

    def _tasks_on(self, d):
        return self._all_tasks().get(d.isoformat(), [])

    def refresh_tasks(self):
        self._tasks = None
        self.update()

    # ---- painting ----
    def paintEvent(self, event):
        if not self.preview:
            # Pick up tasks added from a dialog or a sync since the last draw.
            self._tasks = None
        p = _BoldPainter(self)
        p.bold = _bold_days(self.cfg)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        if self._dragging_clock and self._drag_cache is not None:
            p.drawPixmap(0, 0, self._drag_cache)
            self._draw_clock_guide(p)
            if self._drag_piece == "title":
                self._draw_title(p, *self._title_text)
            elif self._drag_piece == "weather":
                self._draw_weather(p)
            else:
                self._draw_clock(p)
            p.end()
            return
        self._draw_custom_background(p, w, h)
        self._draw_background(p, w, h)
        if self.cfg.get("show_clock", True):
            self._draw_clock(p)
        if self.cfg.get("show_weather", True):
            self._draw_weather(p)
        self._draw_calendar(p)
        self._draw_footer(p)
        p.end()

    def _render_without_clock(self):
        """Everything but the dragged piece (clock or month title), drawn
        once when a drag starts."""
        try:
            dpr = self.devicePixelRatioF() or 1.0
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = _BoldPainter(pm)
            p.bold = _bold_days(self.cfg)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            self._draw_custom_background(p, self.width(), self.height())
            self._draw_background(p, self.width(), self.height())
            if self._drag_piece == "title" and self.cfg.get("show_clock", True):
                self._draw_clock(p)
            if self._drag_piece != "weather" and self.cfg.get("show_weather", True):
                self._draw_weather(p)
            self._hide_title = self._drag_piece == "title"
            try:
                self._draw_calendar(p)
            finally:
                self._hide_title = False
            self._draw_footer(p)
            p.end()
            return pm
        except Exception:
            return None

    # ---- clock and month title: dragging and snapping ----
    def _piece_size(self):
        if self._drag_piece == "title":
            return self._title_size()
        if self._drag_piece == "weather":
            return self._weather_size()
        return self._clock_size()

    def _piece_rect(self):
        if self._drag_piece == "title":
            x, y = self._title_pos()
            w, h = self._title_size()
            return QRect(int(x), int(y), w, h)
        if self._drag_piece == "weather":
            x, y = self._clamp_weather(*self._weather_offset)
            w, h = self._weather_size()
            return QRect(int(x), int(y), w, h)
        return self._clock_rect()

    def _clamp_piece(self, x, y):
        if self._drag_piece == "title":
            w, h = self._title_size()
            return [max(0, min(int(x), self.width() - w)),
                    max(0, min(int(y), self.height() - h))]
        if self._drag_piece == "weather":
            w, h = self._weather_size()
            return [max(0, min(int(x), self.width() - w)),
                    max(0, min(int(y), self.height() - h))]
        return self._clamp_clock(x, y)

    def _clock_rect(self):
        x, y = self._clamp_clock(*self._clock_offset)
        cw, ch = self._clock_size()
        return QRect(x, y, cw, ch)

    def _clock_spots(self):
        """Where a dragged piece can snap: the four corners and the centre."""
        cw, ch = self._piece_size()
        w, h = self.width(), self.height()
        m = 28 if self._full() else 16
        return {
            "top-left": (m, m), "top-right": (w - cw - m, m),
            "bottom-left": (m, h - ch - m), "bottom-right": (w - cw - m, h - ch - m),
            "center": ((w - cw) // 2, (h - ch) // 2),
        }

    def _snap_clock(self, x, y):
        """Snap (x, y) to a spot when close; return x, y, snapped, nearest rect."""
        cw, ch = self._piece_size()
        best, best_d = None, None
        for name, (sx, sy) in self._clock_spots().items():
            d = ((x - sx) ** 2 + (y - sy) ** 2) ** 0.5
            if best_d is None or d < best_d:
                best, best_d = (name, sx, sy), d
        if best is None:
            return x, y, None, None
        name, sx, sy = best
        guide = QRect(int(sx), int(sy), cw, ch) if best_d < 110 else None
        if best_d < 26:
            return int(sx), int(sy), name, guide
        return x, y, None, guide

    def _draw_clock_guide(self, p):
        """A faint outline of the nearest snap spot; solid once snapped."""
        g = self._clock_guide
        if g is None:
            return
        accent = _accent(self.cfg)
        snapped = self._clock_snap is not None
        r = QRectF(g).adjusted(-8, -6, 8, 6)
        pen = QPen(_alpha(accent, 0.9 if snapped else 0.45), 1.4)
        if not snapped:
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(_alpha(accent, 0.12 if snapped else 0.04))
        p.drawRoundedRect(r, 10, 10)
        if self._clock_snap == "center" or (not snapped and g.center() == self.rect().center()):
            # Centre lines, so "exactly in the middle" is easy to see.
            c = QPointF(self.width() / 2, self.height() / 2)
            pen = QPen(_alpha(accent, 0.35), 1, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(c.x(), r.top() - 40), QPointF(c.x(), r.bottom() + 40))
            p.drawLine(QPointF(r.left() - 60, c.y()), QPointF(r.right() + 60, c.y()))

    def _draw_background(self, p, w, h):
        """A sheet of tinted glass: the wallpaper shows through it."""
        cfg = self.cfg
        if not _panel_on(cfg):
            return
        full = self._full()
        a = max(0.0, min(1.0, float(cfg.get("opacity", 0.0))))
        dark = _surface_dark(cfg)
        radius = 0 if full else CARD_RADIUS
        rect = QRectF(0.5, 0.5, w - 1, h - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        if cfg.get("auto_panel", True):
            base = _tint(cfg)
            top = QColor(base).lighter(135 if dark else 100)
            g = QLinearGradient(0, 0, 0, h)
            g.setColorAt(0.0, _alpha(top, a * 0.92))
            g.setColorAt(1.0, _alpha(base, min(1.0, a * 1.06)))
        else:
            g = QLinearGradient(0, 0, w * 0.65, h)
            g.setColorAt(0.0, _alpha(cfg.get("gradient_start", "#f3efe6"), a))
            g.setColorAt(1.0, _alpha(cfg.get("gradient_end", "#e3dccb"), a))
        p.fillPath(path, g)
        # A faint glow of the accent from the top corner gives it depth.
        accent = _accent(cfg)
        glow = QRadialGradient(QPointF(w * 0.92, -h * 0.08), max(w, h) * 0.9)
        glow.setColorAt(0.0, _alpha(accent, 0.16 * min(1.0, a * 2)))
        glow.setColorAt(1.0, _alpha(accent, 0.0))
        p.fillPath(path, glow)
        if not full:
            # Hairline edge plus a lighter top edge, like real glass.
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(_ink(cfg, 34), 1))
            p.drawPath(path)
            shine = QLinearGradient(0, 0, 0, 40)
            shine.setColorAt(0.0, QColor(255, 255, 255, 46 if dark else 120))
            shine.setColorAt(1.0, QColor(255, 255, 255, 0))
            inner = QPainterPath()
            inner.addRoundedRect(rect.adjusted(1, 1, -1, -1), radius - 1, radius - 1)
            p.setPen(QPen(shine, 1))
            p.drawPath(inner)

    def _draw_custom_background(self, p, w, h):
        """A user-chosen background image, scaled to cover (no black bars)."""
        cfg = self.cfg
        path = cfg.get("background_image")
        if not path or not os.path.exists(path):
            return
        if getattr(self, "_bg_path", None) != path:
            self._bg_path = path
            self._bg_pixmap = QPixmap(path)
        pm = getattr(self, "_bg_pixmap", None)
        if pm is None or pm.isNull():
            return
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        iw, ih = pm.width(), pm.height()
        if iw <= 0 or ih <= 0:
            return
        scale = max(w / iw, h / ih)
        dw, dh = iw * scale, ih * scale
        x = (w - dw) / 2.0
        y = (h - dh) / 2.0
        p.drawPixmap(QRectF(x, y, dw, dh), pm, QRectF(0, 0, iw, ih))

    def _clock_size(self):
        """Width and height of the clock with its date line."""
        cfg = self.cfg
        sc = self._clock_scale()
        font = _font(cfg, int((56 if self._full() else 48) * sc), QFont.Weight.Light, -1.0)
        fm = QFontMetricsF(font)
        t = self.now.strftime("%H:%M") if cfg.get("clock_24h", True) else \
            self.now.strftime("%I:%M").lstrip("0")
        w = fm.horizontalAdvance(t)
        if not cfg.get("clock_24h", True):
            fs = QFontMetricsF(_body(cfg, int(13 * sc), QFont.Weight.Medium, 0.6))
            w += 8 + fs.horizontalAdvance(self.now.strftime("%p"))
        f2 = QFontMetricsF(_font(cfg, int((10 if _is_display(cfg) else 9) * sc),
                                 QFont.Weight.DemiBold, 1.6))
        line = self.now.strftime("%A").upper() + " · " + \
            self.now.strftime("%d %B").lstrip("0").upper()
        w = max(w, 2 + f2.horizontalAdvance(line))
        h = fm.ascent() + fm.descent() + 4 + f2.height()
        return int(w) + 2, int(h) + 2

    def _clamp_clock(self, x, y):
        """Keep every edge of the clock inside the calendar, so on screen."""
        cw, ch = self._clock_size()
        x = max(0, min(int(x), self.width() - cw))
        y = max(0, min(int(y), self.height() - ch))
        return [x, y]

    def _clamp_weather(self, x, y):
        w, h = self._weather_size()
        x = max(0, min(int(x), self.width() - w))
        y = max(0, min(int(y), self.height() - h))
        return [x, y]

    def _start_resize(self, piece, pos):
        self._resizing_piece = piece
        if piece == "clock":
            rect = self._clock_rect()
            self._resize_start_scale = self._clock_scale()
        elif piece == "weather":
            r = getattr(self, "_weather_card_rect", None)
            rect = r if r is not None else QRect(0, 0, 1, 1)
            self._resize_start_scale = self._weather_scale()
        else:
            x, y = self._title_pos()
            w, h = self._title_size()
            rect = QRect(int(x), int(y), w, h)
            self._resize_start_scale = self._title_scale()
        self._resize_start_rect = QRect(rect)
        diag = (rect.width() ** 2 + rect.height() ** 2) ** 0.5
        self._resize_start_diag = diag if diag > 1 else 1.0
        self._resize_start_pos = pos

    def _weather_size(self):
        if getattr(self, "_weather_card_size", None):
            return self._weather_card_size
        return (120, 60)

    def _clock_scale(self):
        try:
            return max(0.5, min(4.0, float(self.cfg.get("clock_scale", 1.0) or 1.0)))
        except (TypeError, ValueError):
            return 1.0

    def _weather_scale(self):
        try:
            return max(0.5, min(4.0, float(self.cfg.get("weather_scale", 1.0) or 1.0)))
        except (TypeError, ValueError):
            return 1.0

    def _title_scale(self):
        try:
            return max(0.5, min(4.0, float(self.cfg.get("title_scale", 1.0) or 1.0)))
        except (TypeError, ValueError):
            return 1.0

    def _draw_clock(self, p):
        cfg = self.cfg
        x, y = self._clamp_clock(*self._clock_offset)
        if cfg.get("clock_24h", True):
            t = self.now.strftime("%H:%M")
            suffix = ""
        else:
            t = self.now.strftime("%I:%M").lstrip("0")
            suffix = self.now.strftime("%p")
        sc = self._clock_scale()
        big = int((56 if self._full() else 48) * sc)
        font = _font(cfg, big, QFont.Weight.Light, -1.0)
        p.setFont(font)
        fm = QFontMetricsF(font)
        p.setPen(_ink(cfg, 250))
        p.drawText(QPointF(x, y + fm.ascent()), t)
        if suffix:
            fs = _body(cfg, int(13 * sc), QFont.Weight.Medium, 0.6)
            p.setFont(fs)
            p.setPen(_ink(cfg, 150))
            p.drawText(QPointF(x + fm.horizontalAdvance(t) + 8,
                               y + fm.ascent()), suffix)

        accent = _accent(cfg)
        d = self.now.strftime("%A").upper()
        rest = " · " + self.now.strftime("%d %B").lstrip("0").upper()
        f2 = _font(cfg, int((10 if _is_display(cfg) else 9) * sc), QFont.Weight.DemiBold, 1.6)
        p.setFont(f2)
        fm2 = QFontMetricsF(f2)
        ly = y + fm.ascent() + fm.descent() + 4 + fm2.ascent()
        # (The short accent bar that led the date line read as a stray
        # letter "I" before the day, so it is gone.)
        p.setPen(accent)
        p.drawText(QPointF(x + 2, ly), d)
        p.setPen(_ink(cfg, 150))
        p.drawText(QPointF(x + 2 + fm2.horizontalAdvance(d), ly), rest)
        cw, ch = self._clock_size()
        cxr = int(x + cw - 14)
        cyr = int(y + 2)
        self._clock_close_rect = QRect(cxr, cyr, 12, 12)
        p.setPen(QPen(_ink(cfg, 180), 1.4))
        p.drawLine(QPointF(cxr + 2, cyr + 2), QPointF(cxr + 10, cyr + 10))
        p.drawLine(QPointF(cxr + 10, cyr + 2), QPointF(cxr + 2, cyr + 10))
        if self.edit_mode:
            hr = 9
            hx = int(x + cw - hr - 2)
            hy = int(y + ch - hr - 2)
            self._clock_resize_rect = QRect(hx, hy, hr, hr)
            p.setPen(QPen(_ink(cfg, 180), 1.2))
            p.setBrush(_alpha(_ink(cfg, 180), 0.25))
            p.drawRect(QRectF(hx, hy, hr, hr))
        else:
            self._clock_resize_rect = None

    def _draw_weather(self, p):
        """Weather card on the top left: icon, temperature and condition."""
        cfg = self.cfg
        data = cfg.get("_weather")
        if not isinstance(data, dict):
            return
        full = self._full()
        sc = self._weather_scale()
        icon_size = int((44 if full else 34) * sc)
        temp_size = int((30 if full else 24) * sc)
        cond_size = int((11 if full else 9) * sc)
        x, y = self._clamp_weather(*self._weather_offset)
        color = _ink(cfg, 220)
        style = cfg.get("weather_style", "minimal")
        condition = data.get("condition", "cloudy")
        temp = data.get("temp")
        tstr = (f"{temp:.0f}\u00b0" if isinstance(temp, (int, float)) else "--")
        labels = {"clear": "Clear", "partly": "Partly cloudy",
                  "cloudy": "Cloudy", "fog": "Fog", "rain": "Rain",
                  "snow": "Snow", "storm": "Storm"}
        clabel = labels.get(condition, condition.title())

        ftemp = _body(cfg, temp_size, QFont.Weight.Medium)
        fmtemp = QFontMetricsF(ftemp)
        fcond = _body(cfg, cond_size, QFont.Weight.Normal)
        fmcond = QFontMetricsF(fcond)
        text_w = max(fmtemp.horizontalAdvance(tstr),
                     fmcond.horizontalAdvance(clabel))
        panel_w = icon_size + 12 + int(text_w) + 16
        panel_h = max(icon_size + 16,
                      int(fmtemp.height() + fmcond.height() + 12))
        self._weather_card_size = (panel_w, panel_h)
        self._weather_card_rect = QRect(int(x), int(y), panel_w, panel_h)

        rect = QRectF(x, y, panel_w, panel_h)
        # No tinted panel: keep the weather card transparent so it matches
        # the rest of the calendar.

        ix = x + 8
        iy = y + (panel_h - icon_size) / 2.0
        _draw_weather_icon(p, QRectF(ix, iy, icon_size, icon_size),
                           condition, style, color)
        tx = ix + icon_size + 8
        ty = y + (panel_h - (fmtemp.height() + fmcond.height() + 4)) / 2.0
        p.setFont(ftemp)
        p.setPen(color)
        p.drawText(QPointF(tx, ty + fmtemp.ascent()), tstr)
        p.setFont(fcond)
        p.setPen(_ink(cfg, 150))
        p.drawText(QPointF(tx, ty + fmtemp.height() + 2 + fmcond.ascent()),
                   clabel)
        # Close (X) button on the top-right of the card.
        cxr = int(x + panel_w - 16)
        cyr = int(y + 4)
        self._weather_close_rect = QRect(cxr, cyr, 12, 12)
        p.setPen(QPen(_ink(cfg, 180), 1.4))
        p.drawLine(QPointF(cxr + 2, cyr + 2), QPointF(cxr + 10, cyr + 10))
        p.drawLine(QPointF(cxr + 10, cyr + 2), QPointF(cxr + 2, cyr + 10))
        if self.edit_mode:
            hr = 9
            hx = int(x + panel_w - hr - 2)
            hy = int(y + panel_h - hr - 2)
            self._weather_resize_rect = QRect(hx, hy, hr, hr)
            p.setPen(QPen(_ink(cfg, 180), 1.2))
            p.setBrush(_alpha(_ink(cfg, 180), 0.25))
            p.drawRect(QRectF(hx, hy, hr, hr))
        else:
            self._weather_resize_rect = None

    def _draw_nav(self, p, at_today):
        """Today pill and round arrows, with a hover state."""
        cfg = self.cfg
        accent = _accent(cfg)
        today_r, left, right = self._nav_rects()
        for name, rect, glyph in (("left", left, "‹"),
                                  ("right", right, "›")):
            hover = self._hover_button == name
            p.setPen(QPen(_ink(cfg, 70 if hover else 38), 1))
            p.setBrush(_ink(cfg, 26 if hover else 12))
            p.drawEllipse(rect)
            p.setFont(_body(cfg, 15, QFont.Weight.Medium))
            p.setPen(_ink(cfg, 235))
            p.drawText(rect.adjusted(0, -2, 0, -2), Qt.AlignmentFlag.AlignCenter, glyph)
        hover = self._hover_button == "today"
        if at_today:
            p.setPen(QPen(_ink(cfg, 34), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            ink = _ink(cfg, 120)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_alpha(accent, 1.0 if hover else 0.9))
            ink = _readable_ink(accent)
        p.drawRoundedRect(today_r, today_r.height() / 2, today_r.height() / 2)
        p.setFont(_body(cfg, 9, QFont.Weight.DemiBold, 0.4))
        p.setPen(ink)
        p.drawText(today_r, Qt.AlignmentFlag.AlignCenter, "Today")

    def _title_fonts(self):
        sc = self._title_scale()
        size = int((28 if self._full() else 23) * sc)
        return (_font(self.cfg, size, QFont.Weight.DemiBold, -0.3),
                _font(self.cfg, size, QFont.Weight.Light, -0.3))

    def _title_size(self):
        title, sub = self._title_text
        fh, fy = self._title_fonts()
        fm, fmy = QFontMetricsF(fh), QFontMetricsF(fy)
        w = fm.horizontalAdvance(title) + 8 + fmy.horizontalAdvance(sub)
        return int(w) + 2, int(fm.height()) + 2

    def _title_default(self):
        r = self._cal_rect()
        fm = QFontMetricsF(self._title_fonts()[0])
        # A little higher than before, so the larger title clears the
        # weekday names under it.
        return r.x(), r.y() - fm.ascent() * 0.12

    def _title_pos(self):
        """Top left of the month title: where it was dragged to, or its place."""
        saved = (self.cfg.get("title_positions") or {}).get(self._clock_key())
        if isinstance(saved, (list, tuple)) and len(saved) == 2:
            w, h = self._title_size()
            try:
                return (max(0, min(int(saved[0]), self.width() - w)),
                        max(0, min(int(saved[1]), self.height() - h)))
            except (TypeError, ValueError):
                pass
        return self._title_default()

    def _draw_title(self, p, title, sub):
        cfg = self.cfg
        self._title_text = (title, sub)
        if self._hide_title:
            return
        x, y = self._title_pos()
        fh, fy = self._title_fonts()
        p.setFont(fh)
        fm = QFontMetricsF(fh)
        base = y + fm.ascent()
        p.setPen(_ink(cfg, 250))
        p.drawText(QPointF(x, base), title)
        p.setFont(fy)
        p.setPen(_ink(cfg, 130))
        p.drawText(QPointF(x + fm.horizontalAdvance(title) + 8, base), sub)
        if self.edit_mode:
            w, h = self._title_size()
            hr = 9
            hx = int(x + w - hr - 2)
            hy = int(y + h - hr - 2)
            self._title_resize_rect = QRect(hx, hy, hr, hr)
            p.setPen(QPen(_ink(cfg, 180), 1.2))
            p.setBrush(_alpha(_ink(cfg, 180), 0.25))
            p.drawRect(QRectF(hx, hy, hr, hr))
        else:
            self._title_resize_rect = None

    def _draw_weekdays(self, p, x0, y, cw, today_col=None):
        cfg = self.cfg
        accent = _accent(cfg)
        big = 1.12 if _bold_days(cfg) else 1.0
        p.setFont(_font(cfg, (8.5 if _is_display(cfg) else 8) * big,
                        QFont.Weight.DemiBold, 1.4))
        names = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
        first = first_weekday(cfg)
        for i in range(7):
            wd = (first + i) % 7
            dn = names[wd]
            cell = QRectF(x0 + i * cw, y, cw, 16)
            bold = _bold_days(cfg)
            if i == today_col:
                ink = QColor(accent)
            else:
                ink = _ink(cfg, 250 if bold
                           else (110 if wd >= 5 else 150))
            if bold:
                font = p.font()
                fm = QFontMetricsF(font)
                at = QPointF(cell.center().x() - fm.horizontalAdvance(dn) / 2,
                             cell.y() + (cell.height() + fm.ascent() - fm.descent()) / 2)
                _draw_text_bold(p, at, dn, ink, font, 0.85)
            else:
                p.setPen(ink)
                p.drawText(cell, Qt.AlignmentFlag.AlignCenter, dn)

    def _draw_task_pill(self, p, rect, t, accent, dark, font, fm, label):
        color = QColor(t.get("color") or accent)
        if not color.isValid():
            color = QColor(accent)
        color = _fit(color, dark)
        done = bool(t.get("done"))
        r = rect.height() / 2.6
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_alpha(color, 0.14 if done else 0.26))
        p.drawRoundedRect(rect, r, r)
        bar = QRectF(rect.x() + 3, rect.y() + 3, 2.5, rect.height() - 6)
        p.setBrush(_alpha(color, 0.5 if done else 1.0))
        p.drawRoundedRect(bar, 1.2, 1.2)
        p.setFont(font)
        p.setPen(_ink(self.cfg, 120 if done else 240))
        text = fm.elidedText(label, Qt.TextElideMode.ElideRight, rect.width() - 13)
        base = rect.y() + (rect.height() + fm.ascent() - fm.descent()) / 2.0
        p.drawText(QPointF(rect.x() + 9.5, base), text)
        if done:
            p.setPen(QPen(_ink(self.cfg, 110), 1))
            mid = rect.center().y()
            p.drawLine(QPointF(rect.x() + 9.5, mid),
                       QPointF(rect.x() + 9.5 + fm.horizontalAdvance(text), mid))

    def _draw_calendar(self, p):
        cfg = self.cfg
        if cfg.get("view", "month") == "week":
            self._draw_week(p)
            return
        accent = _accent(cfg)
        dark = _surface_dark(cfg)
        full = self._full()
        ty_today = today()
        at_today = (self.view_year, self.view_month) == (ty_today.year, ty_today.month)

        self._draw_title(p, _upper(cfg, MONTHS[self.view_month - 1]), str(self.view_year))
        self._draw_nav(p, at_today)

        x0, y0, cw, ch = self._grid()
        self._draw_weekdays(p, x0, y0 - 24, cw,
                            self._col_of(ty_today) if at_today else None)

        weeks = self._weeks()
        ribbon_font = _body(cfg, 8 if not full else 9, QFont.Weight.Medium)
        fm_r = QFontMetricsF(ribbon_font)
        gap = 2.5 if not full else 4
        radius = 9 if not full else 12

        for wi, week in enumerate(weeks):
            for di in range(7):
                d = week[di] if di < len(week) else None
                cell = self._cell_rect(wi, di)
                if d is None:
                    continue
                in_month = d.month == self.view_month
                is_today = d == ty_today
                hover = self._hover_date is not None and d == self._hover_date
                inner = self._popped(cell.adjusted(gap, gap, -gap, -gap), d, gap)

                # Every day of the month gets its own outline in the accent:
                # the wallpaper's opposite colour, so the grid stands out.
                if in_month:
                    if is_today:
                        p.setPen(QPen(_alpha(accent, 1.0), 1.6))
                        p.setBrush(_alpha(accent, 0.20))
                    else:
                        p.setPen(QPen(_alpha(accent, 0.62 if hover else 0.30), 1))
                        p.setBrush(_ink(cfg, 22 if hover else (7 if d.weekday() >= 5 else 11)))
                    p.drawRoundedRect(inner, radius, radius)

                # day number; today sits in a solid accent dot
                num_font = _font(cfg, 10 if not full else 12,
                                 QFont.Weight.Bold if is_today else QFont.Weight.Medium)
                p.setFont(num_font)
                fm_n = QFontMetricsF(num_font)
                nx, ny = inner.x() + 7, inner.y() + 5
                if is_today and in_month:
                    label = str(d.day)
                    dia = max(fm_n.height() + 3, fm_n.horizontalAdvance(label) + 9)
                    badge = QRectF(nx - 4, ny - 1, dia, fm_n.height() + 3)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(accent)
                    p.drawRoundedRect(badge, badge.height() / 2, badge.height() / 2)
                    p.setPen(_readable_ink(accent))
                    p.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)
                else:
                    bold = _bold_days(cfg)
                    if not in_month:
                        ink = _ink(cfg, 70 if bold else 55)
                    elif d.weekday() >= 5:
                        ink = _ink(cfg, 215 if bold else 165)
                    else:
                        ink = _ink(cfg, 255 if bold else 235)
                    at = QPointF(nx, ny + fm_n.ascent() + 1)
                    if bold and in_month:
                        _draw_text_bold(p, at, str(d.day), ink, num_font)
                    else:
                        p.setPen(ink)
                        p.drawText(at, str(d.day))
                if not in_month:
                    continue

                tasks = self._tasks_on(d)
                if not tasks:
                    continue
                pill_h = 14 if not full else 17
                step = pill_h + 2
                top = inner.y() + fm_n.height() + 9
                room = int((inner.bottom() - 3 - top) // step)
                if room < 1:
                    # No room for labels: a row of coloured dots instead.
                    for i, t in enumerate(tasks[:5]):
                        c = _fit(QColor(t.get("color") or accent), dark)
                        p.setPen(Qt.PenStyle.NoPen)
                        p.setBrush(c)
                        p.drawEllipse(QPointF(inner.right() - 7 - i * 6,
                                              inner.y() + 9), 2.2, 2.2)
                    continue
                show = min(len(tasks), room)
                if len(tasks) > show:
                    show = max(0, show - 1)
                for i, t in enumerate(tasks[:show]):
                    pill = QRectF(inner.x() + 3, top + i * step,
                                  inner.width() - 6, pill_h)
                    self._draw_task_pill(p, pill, t, accent, dark,
                                         ribbon_font, fm_r, t.get("title", ""))
                if len(tasks) > show:
                    p.setFont(ribbon_font)
                    p.setPen(_ink(cfg, 140))
                    p.drawText(QPointF(inner.x() + 7, top + show * step + fm_r.ascent()),
                               f"+{len(tasks) - show} more")

    def _draw_footer(self, p):
        """Sync state bottom left, edit mode bottom right."""
        cfg = self.cfg
        pad = self._pad()
        y = self.height() - pad + 2
        f = _body(cfg, 8, QFont.Weight.Medium, 0.3)
        p.setFont(f)
        fm = QFontMetricsF(f)
        if self.sync_status:
            ok = not self.sync_status.lower().startswith("sync error")
            busy = self.sync_status.lower().startswith("syncing")
            dot = QColor("#3ecf8e") if ok and not busy else (
                QColor("#ffb547") if busy else QColor("#ff6b6b"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(dot)
            p.drawEllipse(QPointF(pad + 3, y - fm.ascent() / 2 + 1), 2.6, 2.6)
            p.setPen(_ink(cfg, 140))
            p.drawText(QPointF(pad + 11, y), self.sync_status)
        self._draw_sync_button(p, pad, y, fm)
        if getattr(self, "_peeking", False):
            self._draw_peek_hint(p, y)
        self._next_rect = None
        if self.edit_mode and self._full():
            text = "EDIT MODE"
            p.setPen(_accent(cfg))
            p.drawText(QPointF(self.width() - pad - fm.horizontalAdvance(text), y), text)
        elif cfg.get("show_next_up", True):
            self._draw_next_up(p, pad, y)

    def _draw_peek_hint(self, p, y):
        """While Show calendar holds it in front: how to send it back."""
        cfg = self.cfg
        # Full wall covers the screen, so "click elsewhere" only fits corner.
        text = ("Press Esc to send the calendar back"
                if self.layout_mode == "fullwall" else
                "Press Esc, or click anywhere else, to send the calendar back")
        f = _body(cfg, 9, QFont.Weight.DemiBold, 0.3)
        p.setFont(f)
        fm = QFontMetricsF(f)
        w = fm.horizontalAdvance(text) + 28
        h = fm.height() + 10
        r = QRectF((self.width() - w) / 2, y - fm.ascent() - 5, w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_alpha(_accent(cfg), 0.92))
        p.drawRoundedRect(r, h / 2, h / 2)
        p.setPen(_readable_ink(_accent(cfg)))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_sync_button(self, p, pad, y, fm):
        """A small "Sync now" pill after the sync state, bottom left."""
        self._sync_rect = None
        if self.preview:
            return
        cfg = self.cfg
        busy = (self.sync_status or "").lower().startswith("syncing") or \
            getattr(self, "_sync_running", False)
        label = "Syncing" if busy else "Sync now"
        x0 = pad
        if self.sync_status:
            x0 = pad + 11 + fm.horizontalAdvance(self.sync_status) + 10
        h = fm.height() + 6
        r = QRectF(x0, y - fm.ascent() - 3, fm.horizontalAdvance(label) + 24, h)
        hover = self._hover_button == "sync"
        p.setPen(QPen(_ink(cfg, 120 if hover else 60), 1))
        p.setBrush(_ink(cfg, 34) if hover else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, h / 2, h / 2)
        # Circular arrow.
        c = QPointF(r.left() + 10, r.center().y())
        rad = 3.4
        pen = QPen(_ink(cfg, 220 if hover else 170), 1.3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(c.x() - rad, c.y() - rad, rad * 2, rad * 2), 60 * 16, 270 * 16)
        tip = QPointF(c.x() + rad * 0.5, c.y() - rad * 0.87)
        p.drawLine(tip, QPointF(tip.x() + 2.4, tip.y() - 0.6))
        p.drawLine(tip, QPointF(tip.x() + 0.6, tip.y() + 2.4))
        p.setPen(_ink(cfg, 220 if hover else 160))
        p.drawText(QPointF(r.left() + 17, y), label)
        self._sync_rect = r

    def timed_on(self, d):
        """[(start, end, task)] for the timed, not-done tasks of a day, sorted.

        ``end`` is None when the task has no end time.
        """
        out = []
        for t in self._tasks_on(d):
            start = _at(d, t.get("time"))
            if t.get("done") or start is None:
                continue
            end = _at(d, t.get("end"))
            if end is not None and end <= start:
                end += datetime.timedelta(days=1)    # runs past midnight
            out.append((start, end, t))
        out.sort(key=lambda x: x[0])
        return out

    def next_up(self, now=None):
        """The next timed task still to come today: (start, task) or None.

        A task that started less than 10 minutes ago still counts, and a
        meeting with a join link counts until it ends, so it can be joined
        from here while it runs.
        """
        now = now or datetime.datetime.now()
        for start, end, t in self.timed_on(now.date()):
            if start >= now - datetime.timedelta(minutes=10):
                return start, t
            if t.get("link") and end is not None and now < end:
                return start, t
        return None

    def tomorrow_first(self, now=None):
        """(first timed task or None, how many tasks) for tomorrow."""
        now = now or datetime.datetime.now()
        d = now.date() + datetime.timedelta(days=1)
        count = len([t for t in self._tasks_on(d) if not t.get("done")])
        timed = self.timed_on(d)
        return (timed[0] if timed else None), count

    def _evening(self, now):
        """True from the evening nudge time until midnight."""
        if not self.cfg.get("evening_nudge", True):
            return False
        at = _at(now.date(), self.cfg.get("evening_time", "20:00"))
        return at is not None and now >= at

    def _draw_next_up(self, p, pad, y):
        """Bottom right: what comes next today, with a Join button when a
        meeting is about to start. In the evening, once today is done, a quiet
        line about tomorrow instead."""
        cfg = self.cfg
        now = self.now
        f = _body(cfg, 8, QFont.Weight.DemiBold, 0.4)
        fm = QFontMetricsF(f)
        accent = _accent(cfg)
        nxt = self.next_up(now)
        join = ""
        if nxt is None:
            if not self._evening(now):
                return
            first, count = self.tomorrow_first(now)
            if not count:
                return
            if first is not None:
                t = first[2]
                title = (t.get("title") or "").strip()
                label = f"TOMORROW · {time_label(t.get('time'), cfg)}  "
                more = count - 1
            else:
                t = None
                title = f"{count} all-day" if count > 1 else "1 all-day"
                label = "TOMORROW · "
                more = 0
            if more > 0:
                title += f"  +{more} more"
            label_pen = _ink(cfg, 150)
            title_pen = _ink(cfg, 150)
        else:
            at, t = nxt
            mins = int((at - now.replace(second=0, microsecond=0)).total_seconds() // 60)
            if mins <= 0:
                when = "NOW"
            elif mins < 60:
                when = f"IN {mins} MIN"
            else:
                when = time_label(t.get("time"), cfg)
            # The Join button shows up only when the meeting is near.
            if t.get("link") and mins <= JOIN_EARLY_MIN:
                join = "JOIN NOW"
            title = (t.get("title") or "").strip()
            label = f"NEXT · {when}  "
            label_pen = accent
            title_pen = _ink(cfg, 190)
        room = self.width() - 2 * pad - 140 - (fm.horizontalAdvance(join) + 18 if join else 0)
        title = fm.elidedText(title, Qt.TextElideMode.ElideRight, max(40, room * 0.6))
        x = self.width() - pad - fm.horizontalAdvance(label + title)
        if join:
            x -= fm.horizontalAdvance(join) + 18
        p.setFont(f)
        p.setPen(label_pen)
        p.drawText(QPointF(x, y), label)
        p.setPen(title_pen)
        p.drawText(QPointF(x + fm.horizontalAdvance(label), y), title)
        if join:
            jw = fm.horizontalAdvance(join) + 12
            r = QRectF(self.width() - pad - jw, y - fm.ascent() - 3, jw, fm.height() + 5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setPen(_readable_ink(accent))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, join)
            self._next_rect = (r, t.get("link"))

    # ---- week view ----
    def _week_days(self):
        """The seven days of the shown week, from the chosen first day."""
        start = self.week_anchor - datetime.timedelta(days=self._col_of(self.week_anchor))
        return [start + datetime.timedelta(days=i) for i in range(7)]

    def _col_of(self, d):
        """Column of a date: 0 is the first day of the week."""
        return (d.weekday() - first_weekday(self.cfg)) % 7

    def _week_grid(self):
        r = self._cal_rect()
        y = r.y() + 62
        return r.x(), y, r.width() / 7.0, r.bottom() - y

    def _draw_week(self, p):
        cfg = self.cfg
        accent = _accent(cfg)
        dark = _surface_dark(cfg)
        days = self._week_days()
        ty = today()
        at_today = ty in days

        first, last = days[0], days[-1]
        if first.month == last.month:
            title = f"{first.day} – {last.day} {MONTHS[first.month - 1]}"
        else:
            title = (f"{first.day} {MONTHS[first.month - 1][:3]} – "
                     f"{last.day} {MONTHS[last.month - 1][:3]}")
        self._draw_title(p, _upper(cfg, title), str(last.year))
        self._draw_nav(p, at_today)

        x0, y0, cw, ch = self._week_grid()
        self._draw_weekdays(p, x0, y0 - 24, cw,
                            self._col_of(ty) if at_today else None)

        ribbon = _body(cfg, 9, QFont.Weight.Medium)
        fm_r = QFontMetricsF(ribbon)
        for i, d in enumerate(days):
            cell = QRectF(x0 + i * cw, y0, cw, ch)
            inner = cell.adjusted(3, 0, -3, 0)
            is_today = d == ty
            hover = self._hover_date == d
            inner = self._popped(inner, d, 3)
            if is_today:
                p.setPen(QPen(_alpha(accent, 1.0), 1.6))
                p.setBrush(_alpha(accent, 0.18))
            else:
                p.setPen(QPen(_alpha(accent, 0.62 if hover else 0.30), 1))
                p.setBrush(_ink(cfg, 22 if hover else 11))
            p.drawRoundedRect(inner, 12, 12)

            nf = _font(cfg, 20, QFont.Weight.DemiBold if is_today else QFont.Weight.Light)
            p.setFont(nf)
            fm_n = QFontMetricsF(nf)
            p.setPen(accent if is_today else _ink(cfg, 240))
            p.drawText(QPointF(inner.x() + 10, inner.y() + 8 + fm_n.ascent()), str(d.day))

            tasks = self._tasks_on(d)
            step = 22
            top = inner.y() + 16 + fm_n.height()
            room = int((inner.bottom() - 6 - top) // step)
            show = min(len(tasks), max(0, room - (1 if len(tasks) > room else 0)))
            for n, t in enumerate(tasks[:show]):
                pill = QRectF(inner.x() + 5, top + n * step, inner.width() - 10, 19)
                label = t.get("title", "")
                if t.get("time"):
                    label = t["time"] + "  " + label
                self._draw_task_pill(p, pill, t, accent, dark, ribbon, fm_r, label)
            if len(tasks) > show:
                p.setFont(ribbon)
                p.setPen(_ink(cfg, 140))
                p.drawText(QPointF(inner.x() + 10, top + show * step + fm_r.ascent() + 2),
                           f"+{len(tasks) - show} more")

    def set_view(self, view):
        """Month view or week view."""
        if view == self.cfg.get("view", "month"):
            return
        self.cfg["view"] = view
        save_config(self.cfg)
        self.apply_settings(self.cfg)

    # ---- colour pickers ----
    def _own_text_colour(self):
        """The user chose a text colour: stop following the wallpaper."""
        self.cfg["auto_text"] = False
        self.cfg.pop("_auto_ink", None)

    def pick_color(self, key, title):
        cur = QColor(self.cfg.get(key, "#ffffff"))
        col = QColorDialog.getColor(cur, None, title)
        if col.isValid():
            self.cfg[key] = col.name()
            if key == "text_color":
                self._own_text_colour()
            save_config(self.cfg)
            self.update()

    def pick_from_screen(self, key, title):
        dlg = ScreenEyedropper(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.color and dlg.color.isValid():
            self.cfg[key] = dlg.color.name()
            if key == "text_color":
                self._own_text_colour()
            save_config(self.cfg)
            self.update()

    # ---- mouse handling ----
    def _date_at(self, pos):
        if self.cfg.get("view", "month") == "week":
            x0, y0, cw, ch = self._week_grid()
            days = self._week_days()
            for i, d in enumerate(days):
                if QRectF(x0 + i * cw, y0, cw, ch).contains(QPointF(pos)):
                    return d
            return None
        weeks = self._weeks()
        for wi, week in enumerate(weeks):
            for di, d in enumerate(week):
                if self._cell_rect(wi, di).contains(QPointF(pos)):
                    return d if d.month == self.view_month else None
        return None

    def _button_at(self, pos):
        today_r, left, right = self._nav_rects()
        pt = QPointF(pos)
        sr = getattr(self, "_sync_rect", None)
        if sr is not None and sr.adjusted(-3, -3, 3, 3).contains(pt):
            return "sync"
        cr = getattr(self, "_clock_close_rect", None)
        if cr is not None and cr.adjusted(-4, -4, 4, 4).contains(pt):
            return "hide_clock"
        wr = getattr(self, "_weather_close_rect", None)
        if wr is not None and wr.adjusted(-4, -4, 4, 4).contains(pt):
            return "hide_weather"
        for piece, rect_attr in (("clock", "_clock_resize_rect"),
                                 ("weather", "_weather_resize_rect"),
                                 ("title", "_title_resize_rect")):
            rr = getattr(self, rect_attr, None)
            if rr is not None and rr.adjusted(-4, -4, 4, 4).contains(pt):
                return "resize_" + piece
        nr = getattr(self, "_next_rect", None)
        if nr and nr[0].adjusted(-4, -4, 4, 4).contains(pt):
            return "join"
        if left.contains(pt):
            return "left"
        if right.contains(pt):
            return "right"
        if today_r.contains(pt):
            return "today"
        return None

    def go_to_today(self):
        """Jump back to this month (or this week)."""
        d = datetime.date.today()
        self.view_year, self.view_month = d.year, d.month
        self.week_anchor = d
        self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        button = self._button_at(pos)
        if button == "left":
            self._prev_month()
            self.update()
            return
        if button == "right":
            self._next_month()
            self.update()
            return
        if button == "sync":
            self._sync_all()
            self.update()
            return
        if button == "today":
            self.go_to_today()
            return
        if button == "join":
            open_link(self._next_rect[1])
            return
        if button == "hide_clock":
            self.cfg["show_clock"] = False
            save_config(self.cfg)
            self.update()
            return
        if button == "hide_weather":
            self.cfg["show_weather"] = False
            save_config(self.cfg)
            self.update()
            return
        if button and button.startswith("resize_"):
            piece = button.split("_", 1)[1]
            self._start_resize(piece, pos)
            return
        if self.cfg.get("title_draggable", True) and self._title_text[0]:
            tx, ty = self._title_pos()
            tw, th = self._title_size()
            if QRectF(tx, ty, tw, th).adjusted(-4, -4, 4, 4).contains(QPointF(pos)):
                self._drag_piece = "title"
                self._dragging_clock = True
                self._clock_drag_start = pos - QPoint(int(tx), int(ty))
                self._drag_cache = self._render_without_clock()
                self._clock_snap = None
                self._clock_guide = None
                return
        if (self.cfg.get("weather_draggable", True) and
                self.cfg.get("show_weather", True)):
            wr = getattr(self, "_weather_card_rect", None)
            if wr is not None and QRectF(wr).adjusted(-4, -4, 4, 4).contains(QPointF(pos)):
                self._drag_piece = "weather"
                self._dragging_clock = True
                x0, y0 = self._clamp_weather(*self._weather_offset)
                self._clock_drag_start = pos - QPoint(x0, y0)
                self._drag_cache = self._render_without_clock()
                self._clock_snap = None
                self._clock_guide = None
                return
        if self.cfg.get("clock_draggable", True) and self.cfg.get("show_clock", True):
            cx, cy = self._clamp_clock(*self._clock_offset)
            f = _font(self.cfg, 56 if self._full() else 48, QFont.Weight.Light)
            fm = QFontMetricsF(f)
            if cx <= pos.x() <= cx + fm.horizontalAdvance("00:00") + 20 and \
                    cy <= pos.y() <= cy + fm.height() + 26:
                self._drag_piece = "clock"
                self._dragging_clock = True
                self._clock_drag_start = pos - QPoint(cx, cy)
                self._drag_cache = self._render_without_clock()
                self._clock_snap = None
                self._clock_guide = None
                return
        self._press_pos = pos
        self._press_global = event.globalPosition().toPoint()
        if self.layout_mode == "corner":
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()

    # ---- hover pop ----
    def _set_hover_date(self, d):
        if d == self._hover_date:
            return
        self._hover_date = d
        if d is not None:
            self._pop.setdefault(d, 0.0)
        if not self._pop_timer.isActive():
            self._pop_timer.start()
        self.update()

    def _step_pop(self):
        """Ease every day toward its target: the hovered day up, others down."""
        moving = False
        for d in list(self._pop):
            target = 1.0 if d == self._hover_date else 0.0
            v = self._pop[d] + (target - self._pop[d]) * 0.32
            if abs(target - v) < 0.02:
                v = target
            else:
                moving = True
            if v == 0.0 and target == 0.0:
                del self._pop[d]
            else:
                self._pop[d] = v
        if not moving:
            self._pop_timer.stop()
        self.update()

    def _popped(self, inner, d, gap):
        """The day's box, grown and lifted a little by its hover pop."""
        v = self._pop.get(d, 0.0)
        if v <= 0.0:
            return inner
        # Ease out, and never grow past the gap so neighbours stay untouched.
        e = 1 - (1 - v) ** 3
        g = gap * 0.9 * e
        lift = min(1.5, gap * 0.4) * e
        return inner.adjusted(-g, -g - lift, g, g - lift)

    def _poll_cursor(self):
        """View-only full wall: find the hovered day from the cursor itself."""
        if self.preview or not self._click_through:
            self._cursor_timer.stop()
            return
        if not self.isVisible():
            return
        from PyQt6.QtGui import QCursor
        gpos = QCursor.pos()
        if gpos == self._cursor_last:
            # Still: now and then make sure Qt has not reset the style.
            self._cursor_idle += 1
            if self._cursor_idle % 8 == 0 and self._through_now \
                    and sys.platform == "win32":
                self._win_through(True)
            return
        self._cursor_last = gpos
        self._cursor_idle = 0
        pos = self.mapFromGlobal(gpos)
        near = self._near_button(pos)
        want = 40 if near else 300
        if self._cursor_timer.interval() != want:
            self._cursor_timer.setInterval(want)
        # Over a button: take this click. Anywhere else: let it through.
        hot = near and self._cursor_on_button()
        if hot == self._through_now:
            self._set_input(not hot)
            self._hover_button = self._button_at(pos) if hot else None
            self.setCursor(Qt.CursorShape.PointingHandCursor if hot
                           else Qt.CursorShape.ArrowCursor)
            self.update()

    def _near_button(self, pos, margin=90):
        """True when the cursor is close to one of the calendar's buttons."""
        if not self.rect().contains(pos):
            return False
        pt = QPointF(pos)
        try:
            rects = list(self._nav_rects())
        except Exception:
            rects = []
        for extra in (getattr(self, "_sync_rect", None),
                      (getattr(self, "_next_rect", None) or (None,))[0]):
            if extra is not None:
                rects.append(extra)
        return any(QRectF(r).adjusted(-margin, -margin, margin, margin).contains(pt)
                   for r in rects)

    def _cursor_on_desktop(self):
        """True when nothing but the desktop is under the cursor."""
        if sys.platform != "win32":
            # macOS: the calendar sits on the desktop level, and a hover pop
            # behind another window is not seen, so no check is needed.
            return True
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            user32.WindowFromPoint.restype = wintypes.HWND
            user32.WindowFromPoint.argtypes = [wintypes.POINT]
            user32.GetAncestor.restype = wintypes.HWND
            user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
            user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))  # physical pixels
            hwnd = user32.WindowFromPoint(pt)
            if not hwnd:
                return False
            root = user32.GetAncestor(hwnd, 2)  # GA_ROOT
            if root and int(root) == int(self.winId()):
                return True
            buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(root or hwnd, buf, 64)
            return buf.value in ("Progman", "WorkerW")
        except Exception:
            return True

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        if self._resizing_piece:
            rect = self._resize_start_rect
            dx = pos.x() - rect.x()
            dy = pos.y() - rect.y()
            cur_diag = (dx * dx + dy * dy) ** 0.5
            if cur_diag > 1:
                scale = self._resize_start_scale * (cur_diag / self._resize_start_diag)
                scale = max(0.5, min(4.0, scale))
                key = self._resizing_piece + "_scale"
                self.cfg[key] = scale
                self.update()
            return
        if self._dragging_clock:
            before = self._piece_rect()
            old_guide = self._clock_guide
            new = pos - self._clock_drag_start
            x, y = self._clamp_piece(new.x(), new.y())
            x, y, snap, guide = self._snap_clock(x, y)
            x, y = self._clamp_piece(x, y)
            if [x, y] == [before.x(), before.y()] and guide == old_guide \
                    and snap == self._clock_snap:
                return
            if self._drag_piece == "title":
                self.cfg.setdefault("title_positions", {})[self._clock_key()] = [x, y]
            elif self._drag_piece == "weather":
                self._weather_offset = [x, y]
            else:
                self._clock_offset = [x, y]
            self._clock_snap = snap
            self._clock_guide = guide
            # Saved once on release; here only the moved area is redrawn.
            dirty = before.united(self._piece_rect()).adjusted(-12, -12, 12, 12)
            for g in (old_guide, guide):
                if g is not None:
                    dirty = dirty.united(g.adjusted(-80, -60, 80, 60))
            if self._drag_cache is None:
                self.update()
            else:
                self.update(dirty)
            return
        # Days pop up under the cursor in edit mode (and in the tray
        # pop-up), not while the calendar is just being looked at.
        hover = self._date_at(pos) if (self.edit_mode or
                                       self.layout_mode == "tray") else None
        button = self._button_at(pos)
        if hover != self._hover_date or button != self._hover_button:
            self._set_hover_date(hover)
            self._hover_button = button
            self.setCursor(Qt.CursorShape.PointingHandCursor
                           if (hover or button) else Qt.CursorShape.ArrowCursor)
            self.update()
        if self._press_global is None:
            return
        delta = event.globalPosition().toPoint() - self._press_global
        if self.layout_mode == "corner" and (self._dragging_window or delta.manhattanLength() > 4):
            self._dragging_window = True
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def enterEvent(self, event):
        self._mouse_inside = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._mouse_inside = False
        self._set_hover_date(None)
        self._hover_button = None
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._resizing_piece:
            save_config(self.cfg)
            self._resizing_piece = None
            self._resize_start_rect = None
            self.update()
            # fall through to reset flags
        if self._dragging_clock:
            if self._drag_piece == "title":
                pass
            elif self._drag_piece == "weather":
                self.cfg["weather_pos"] = list(self._weather_offset)
            else:
                positions = self.cfg.setdefault("clock_positions", {})
                positions[self._clock_key()] = list(self._clock_offset)
                self.cfg["clock_pos"] = list(self._clock_offset)
            save_config(self.cfg)
            self._drag_piece = None
            self._drag_cache = None
            self._clock_snap = None
            self._clock_guide = None
            self.update()
        self._dragging_clock = False
        if self._dragging_window:
            self._dragging_window = False
            self._snap_window()
            self._clamp_to_screen()
            self.cfg["window_pos"] = [self.x(), self.y()]
            save_config(self.cfg)
        elif self._press_pos is not None:
            self._handle_day_click(self._press_pos)
        self._press_pos = None
        self._press_global = None

    def _snap_window(self):
        if not self.cfg.get("edge_snap", True) or self.layout_mode != "corner":
            return
        screen = QApplication.screenAt(self.frameGeometry().center()) or self._screen()
        g = screen.availableGeometry()
        x, y = self.x(), self.y()
        margin = 18
        if abs(x - g.left()) < margin:
            x = g.left()
        if abs(g.right() - (x + self.width())) < margin:
            x = g.right() - self.width() + 1
        if abs(y - g.top()) < margin:
            y = g.top()
        if abs(g.bottom() - (y + self.height())) < margin:
            y = g.bottom() - self.height() + 1
        self.move(x, y)

    def _handle_day_click(self, pos):
        d = self._date_at(pos)
        if d is None:
            return
        self._dialog_open = True
        try:
            dlg = DayDetailDialog(self, d.isoformat(), self.cfg)
            dlg.exec()
        finally:
            self._dialog_open = False
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if getattr(self, "_peeking", False) and not self.edit_mode:
                self._end_peek()
                return
            if self.edit_mode:
                self.set_edit_mode(False)
                return
            self._user_hidden = True
            self.hide()
            return
        if event.key() == Qt.Key.Key_Right:
            self._next_month()
            self.update()
        elif event.key() == Qt.Key.Key_Left:
            self._prev_month()
            self.update()
        elif event.key() == Qt.Key.Key_T:
            self.go_to_today()

    def _next_month(self):
        if self.cfg.get("view", "month") == "week":
            self.week_anchor += datetime.timedelta(days=7)
            return
        if self.view_month == 12:
            self.view_month = 1
            self.view_year += 1
        else:
            self.view_month += 1

    def _prev_month(self):
        if self.cfg.get("view", "month") == "week":
            self.week_anchor -= datetime.timedelta(days=7)
            return
        if self.view_month == 1:
            self.view_month = 12
            self.view_year -= 1
        else:
            self.view_month -= 1

    def next_screen(self):
        n = len(QApplication.screens())
        if n <= 1:
            return
        self.cfg["screen_index"] = (self.cfg.get("screen_index", 0) + 1) % n
        save_config(self.cfg)
        if self.layout_mode == "corner":
            geo = self._screen().availableGeometry()
            self.move(geo.left() + 20, geo.top() + 20)
            self._clamp_to_screen()
        self.update()

    def refresh_look(self):
        """Colours, font, clock or panel changed: redraw without moving."""
        self._clock_offset = self._clock_offset_for(
            self.layout_mode, self.cfg.get("view", "month"))
        self._tasks = None
        if self.layout_mode != "tray" or self.isVisible():
            self.apply_opacity()
        QTimer.singleShot(0, self._sample_ink)
        self.update()

    def open_from_tray(self):
        """Show the calendar from the tray icon.

        In the tray layout it pops up above the tray, like a menu, and closes
        again when it loses focus. The desktop layouts never come in front of
        other apps: the calendar is only made visible again on the desktop.
        """
        self._user_hidden = False
        if self.layout_mode != "tray":
            # Before, this only made it visible again on the desktop, so when
            # it was already there (behind other apps) nothing happened.
            self._peek()
            QTimer.singleShot(300, self._sample_ink)
            return
        self._quiet_until = time.time() + 20
        w, h = (900, 560) if self.cfg.get("view", "month") == "week" else (500, 560)
        geo = self._screen().availableGeometry()
        self.resize(w, h)
        self.move(geo.right() - w - 12, geo.bottom() - h - 12)
        self.show()
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(300, self._sample_ink)
        self.update()

    def _pinned_to_desktop(self):
        """True while the calendar must stay under every other window."""
        return (not self.preview and self.layout_mode in ("corner", "fullwall")
                and self._desktop_only() and not self._dialog_open)

    def nativeEvent(self, event_type, message):
        """Windows: refuse every attempt to bring the calendar in front.

        Clicking the calendar, Win+D, Alt+Tab or another app closing all ask
        Windows to move it up the stack. Each such move passes through
        WM_WINDOWPOSCHANGING first; here it is turned into "go to the bottom",
        so the calendar never covers another app, not even for a moment.
        """
        if sys.platform == "win32" and getattr(self, "_peeking", False):
            try:
                import ctypes
                from ctypes import wintypes
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0312 and msg.wParam == _ESC_HOTKEY_ID:  # WM_HOTKEY
                    QTimer.singleShot(0, self._end_peek)
                    return True, 0
            except Exception:
                pass
        if sys.platform == "win32" and self._pinned_to_desktop():
            try:
                _pin_bottom(int(message))
            except Exception:
                pass
        # Let Qt handle the message as usual. Never hand back
        # super().nativeEvent(): newer PyQt6 builds (6.12+) return
        # (False, None) from it, and passing that None back to Qt crashes the
        # app with an access violation the moment the window is shown.
        return False, 0

    def _unminimize(self, drop=True):
        """Undo a minimize: the desktop calendar has no taskbar button, so a
        minimized calendar (Win+D, Show desktop, or a tool hiding windows)
        could never be brought back, and Show calendar seemed to do nothing."""
        if not self.isMinimized() or self.preview:
            return
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.showNormal()
        if self.layout_mode == "fullwall":
            self.setGeometry(self._wall_rect())
        if drop:
            self._drop_to_bottom()
        self.update()

    def changeEvent(self, event):
        super().changeEvent(event)
        from PyQt6.QtCore import QEvent
        if (event.type() == QEvent.Type.WindowStateChange and not self.preview
                and self.layout_mode in ("corner", "fullwall")
                and self.isMinimized() and not self._user_hidden):
            QTimer.singleShot(0, self._unminimize)
        if (event.type() == QEvent.Type.ActivationChange and not self.preview
                and self.layout_mode == "tray" and not self.isActiveWindow()
                and not self._dialog_open):
            QTimer.singleShot(150, self._hide_tray_popup)

    def _hide_tray_popup(self):
        if (self.layout_mode == "tray" and not self.isActiveWindow()
                and not self._dialog_open and self.isVisible()):
            self.popup_hidden_at = time.time()
            self.hide()
