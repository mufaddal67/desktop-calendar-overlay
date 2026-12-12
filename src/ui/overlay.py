"""Desktop calendar overlay window with multiple layouts."""
import datetime, os, sys, time

from PyQt6.QtCore import (Qt, QTimer, QRect, QRectF, QPoint, QPointF,
                          QPropertyAnimation, QEasingCurve)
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
from calendar_model import month_grid, MONTHS, DAYS, today
from integrations.google_calendar import is_available as g_ok, fetch_events as g_fetch
from integrations.ical import parse_ics
from integrations.apple_calendar import fetch_events as apple_fetch
from ui.theme import settings_qss, apply_dark_title_bar

CARD_RADIUS = 22


def _font(cfg, size, weight=QFont.Weight.Normal, spacing=0.0):
    f = QFont(cfg.get("font_family", "Segoe UI"),
              int(round(size * cfg.get("font_scale", 1.0))), weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def _alpha(color, a):
    """QColor from a hex string with an alpha 0..1."""
    c = QColor(color)
    if not c.isValid():
        c = QColor("#c1442e")
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _auto_light(cfg):
    """True when the text is light because the wallpaper is dark."""
    if not cfg.get("auto_text", True):
        return False
    try:
        panel_on = (bool(cfg.get("gradient_enabled", False)) and
                    float(cfg.get("opacity", 0.0)) > 0.01)
    except Exception:
        panel_on = False
    ink = QColor(cfg.get("_auto_ink") or "")
    if not ink.isValid():
        return False
    lum = 0.299 * ink.red() + 0.587 * ink.green() + 0.114 * ink.blue()
    return not panel_on and lum > 140


def _brighten(color):
    """Lift a colour for a dark wallpaper. Hue, saturation and alpha stay."""
    h, s, l, a = color.getHslF()
    if h < 0:
        h = 0.0
    return QColor.fromHslF(h, s, min(0.88, max(l, 0.68)), a)


def _accent(cfg):
    """The accent from settings, or the default terracotta.

    On a dark wallpaper it gets brighter so it stays readable, but it keeps
    the hue the user picked.
    """
    c = QColor(cfg.get("accent", "#c1442e"))
    if not c.isValid():
        c = QColor("#c1442e")
    return _brighten(c) if _auto_light(cfg) else c


def _ink(cfg, a=255):
    """Text colour: the wallpaper pick, or the colour the user chose."""
    hex_ink = cfg.get("text_color", "#1c1a17")
    if cfg.get("auto_text", True):
        # A paper panel hides the wallpaper, so text on it stays dark.
        try:
            panel_on = (bool(cfg.get("gradient_enabled", False)) and
                        float(cfg.get("opacity", 0.0)) > 0.01)
        except Exception:
            panel_on = False
        if not panel_on and cfg.get("_auto_ink"):
            hex_ink = cfg["_auto_ink"]
    c = QColor(hex_ink)
    if not c.isValid():
        c = QColor("#1c1a17")
    c.setAlpha(int(max(0, min(255, a))))
    return c


def _readable_ink(color):
    """Dark ink on a bright colour, white ink on a dark one."""
    c = QColor(color)
    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue() if c.isValid() else 0
    return QColor("#0f1219") if lum > 140 else QColor("#ffffff")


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
        self.setMinimumSize(540, 470)
        self.setStyleSheet(settings_qss(cfg.get("accent", "#c1442e")))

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
        title = QLabel(nice)
        title.setObjectName("DayTitle")
        self.sub = QLabel("")
        self.sub.setObjectName("DaySubtitle")
        head.addWidget(title)
        head.addWidget(self.sub)
        root.addLayout(head)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search This Day")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._refresh)
        root.addWidget(self.search)

        self.listw = QListWidget()
        self.listw.itemChanged.connect(self._item_changed)
        self.listw.itemSelectionChanged.connect(self._load_selected)
        root.addWidget(self.listw, 1)

        editor = QFrame()
        editor.setStyleSheet("QFrame{background:#faf6ec;border:1px solid rgba(23,22,15,0.13);"
                             "border-radius:12px;}")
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
        self.color.setFixedWidth(110)
        for c in cfg["task_colors"]:
            self.color.addItem(c)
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
        btns.addStretch(1)
        close = QPushButton("Close")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel)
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
            item = QListWidgetItem(txt)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if t.get("done")
                               else Qt.CheckState.Unchecked)
            item.setForeground(QColor(t.get("color", self.cfg["accent"])))
            # Keep the place in the full list, so a search cannot mix up tasks.
            item.setData(Qt.ItemDataRole.UserRole, i)
            if t.get("source"):
                item.setToolTip("From: " + str(t.get("source")))
            self.listw.addItem(item)
        self._loading = False
        done = sum(1 for t in all_tasks if t.get("done"))
        text = f"{len(all_tasks)} task(s)   -   {done} done"
        if len(found) != len(all_tasks):
            text += f"   -   {len(found)} shown"
        self.sub.setText(text)

    def _index_of(self, row):
        """The place in the full task list for a shown row."""
        item = self.listw.item(row)
        if item is None:
            return None
        idx = item.data(Qt.ItemDataRole.UserRole)
        return idx if isinstance(idx, int) else row

    def _item_changed(self, item):
        if self._loading:
            return
        idx = self._index_of(self.listw.row(item))
        if idx is None:
            return
        update_task(self.date_str, idx,
                    done=(item.checkState() == Qt.CheckState.Checked))
        done = sum(1 for i in range(self.listw.count())
                   if self.listw.item(i).checkState() == Qt.CheckState.Checked)
        self.sub.setText(f"{self.listw.count()} task(s)   -   {done} done")

    def _load_selected(self):
        if self._loading:
            return
        idx = self._index_of(self.listw.currentRow())
        tasks = tasks_for(self.date_str)
        if idx is not None and 0 <= idx < len(tasks):
            t = tasks[idx]
            self.title.setText(t.get("title", ""))
            self.time.setText(t.get("time", ""))
            self.color.setCurrentText(t.get("color", self.cfg["accent"]))

    def _add(self):
        title = self.title.text().strip()
        if not title:
            return
        add_task(self.date_str, {"title": title,
                                 "color": self.color.currentText(),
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
        update_task(self.date_str, idx, title=title,
                    time=self.time.text().strip(),
                    color=self.color.currentText())
        self._refresh()

    def _del(self):
        idx = self._index_of(self.listw.currentRow())
        if idx is not None:
            delete_task(self.date_str, idx)
            self._refresh()


class Overlay(QWidget):
    def __init__(self, desktop_mode=True):
        super().__init__()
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
        self._clock_offset = self._clock_offset_for(
            self.layout_mode, self.cfg.get("view", "month"))
        self._window_offset = self.cfg.get("window_pos")
        self._press_pos = None
        self._press_global = None
        self._faded = False
        self._anim = None
        self._last_status = None
        self.week_anchor = datetime.date.today()
        self._on_desktop = False
        self._user_hidden = False
        self._quiet_until = 0.0
        self._dialog_open = False
        self._mouse_inside = False
        self._ink_at = 0.0
        self._hover_date = None
        self.setMouseTracking(True)
        self._setup_window()
        self._apply_layout(initial=True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        self._desk_timer = QTimer(self)
        self._desk_timer.timeout.connect(self._keep_on_desktop)
        self._desk_timer.start(1200)
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._sync_all)
        self._sync_timer.start(self.cfg.get("sync_interval_minutes", 15) * 60 * 1000)
        QTimer.singleShot(2000, self._sync_all)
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

    def _screen(self):
        screens = QApplication.screens()
        idx = self.cfg.get("screen_index", 0) or 0
        if 0 <= idx < len(screens):
            return screens[idx]
        return QApplication.primaryScreen()

    def _drop_to_bottom(self):
        """Send the widget behind every app at once, without a delay."""
        if sys.platform != "win32" or self.layout_mode not in ("corner", "fullwall"):
            return
        if not self._desktop_only() or self.edit_mode or self._dialog_open:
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
                                            keep_at_bottom, parent_to_desktop)
        except Exception:
            return
        hwnd = int(self.winId())
        if self.layout_mode == "fullwall" and self.cfg.get("keep_icons_on_top"):
            if not is_on_desktop_layer(hwnd):
                parent_to_desktop(hwnd)
            return
        if is_on_desktop_layer(hwnd):
            detach_from_desktop(hwnd)
        keep_at_bottom(hwnd)

    def _apply_layout(self, initial=False):
        mode = self.layout_mode
        # Always check: the shell has many desktop layers, and a window that
        # stays in any of them cannot be clicked or dragged.
        if mode != "fullwall" and (self._on_desktop or self.isVisible()):
            self._detach_desktop()
        if mode == "fullwall":
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            if sys.platform == "darwin":
                # Full screen on macOS creates a new Space. Keep it on the
                # main screen instead.
                self.showNormal()
            else:
                self.showFullScreen()
            self.setGeometry(self._screen().geometry())
            self._drop_to_bottom()
            for _ms in (60, 200, 600, 1200):
                QTimer.singleShot(_ms, self._drop_to_bottom)
        elif mode == "corner":
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            self.setWindowOpacity(1.0)
            self.showNormal()
            self._detach_desktop()
            self.resize(*(900, 560) if self.cfg.get("view", "month") == "week"
                         else (500, 560))
            if self._window_offset:
                self.move(self._window_offset[0], self._window_offset[1])
            else:
                geo = self._screen().availableGeometry()
                self.move(geo.right() - 520, geo.top() + 24)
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
        """Read the wallpaper and keep a text colour that stays readable."""
        self._ink_at = time.time()
        if not self.cfg.get("auto_text", True):
            if self.cfg.pop("_auto_ink", None):
                self.update()
            return
        try:
            from ui.wallpaper import auto_ink
            got = auto_ink(self.frameGeometry(), self._screen())
        except Exception:
            got = None
        if got and got != self.cfg.get("_auto_ink"):
            self.cfg["_auto_ink"] = got
            self.update()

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
        return [28, 22]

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
        if cfg:
            self.cfg = cfg
        self.layout_mode = self.cfg.get("layout", "corner")
        self._clock_offset = self._clock_offset_for(
            self.layout_mode, self.cfg.get("view", "month"))
        self._window_offset = self.cfg.get("window_pos")
        self._sync_timer.start(max(1, int(self.cfg.get("sync_interval_minutes", 15))) * 60 * 1000)
        if self.layout_mode in ("fullwall", "corner"):
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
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
        QTimer.singleShot(250, self._sample_ink)
        self.update()

    def set_edit_mode(self, on):
        self.edit_mode = bool(on)
        if self.layout_mode == "fullwall":
            if on:
                # Editable: take the calendar off the wallpaper layer so it sits
                # above the desktop icons and takes clicks on its days.
                self._detach_desktop()
                self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                                  False)
                self.setWindowOpacity(1.0)
                self.raise_()
                self.activateWindow()
            else:
                # View only: let clicks reach the desktop icons behind it, and
                # make it a little more see-through so they show. In icon mode
                # the calendar goes back on the wallpaper layer, under the icons.
                self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                                  True)
                self.setWindowOpacity(0.6)
                if self.cfg.get("keep_icons_on_top"):
                    self._settle_layer()
        else:
            # Corner and tray modes always take clicks.
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                              False)
            self.setWindowOpacity(1.0)
        if self.edit_mode_callback is not None:
            try:
                self.edit_mode_callback(self.edit_mode)
            except Exception:
                pass
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self.layout_mode == "fullwall":
            QTimer.singleShot(0, self._show_fullwall)
        if self.cfg.get("fade_in", True) and not self._faded and self.layout_mode != "fullwall":
            self._faded = True
            self.setWindowOpacity(0.0)
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(220)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.start()
            self._anim = anim

    # ---- desktop staying ----
    def _desktop_only(self):
        return bool(self.cfg.get("desktop_only", True))

    def _show_fullwall(self):
        """Full wall: take the whole screen, then stay behind other apps."""
        if self.layout_mode != "fullwall":
            return
        self._detach_desktop()
        if sys.platform == "darwin":
            self.showNormal()
        else:
            self.showFullScreen()
        self.setGeometry(self._screen().geometry())
        self._drop_to_bottom()
        # Keep the view-only look when the calendar opens in that state.
        self.set_edit_mode(self.edit_mode)

    def _keep_on_desktop(self):
        """Full wall: use the wallpaper layer. Corner: stay at the bottom."""
        if not self._desktop_only() or self.edit_mode or self._user_hidden:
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
            if self.layout_mode == "fullwall" and not self.isFullScreen() and sys.platform != "darwin":
                self.showFullScreen()
            if self.layout_mode == "fullwall" and sys.platform == "darwin":
                self.setGeometry(self._screen().geometry())

    def _tick(self):
        self.now = datetime.datetime.now()
        if self.sync_status and self.sync_status != self._last_status:
            self._last_status = self.sync_status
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
        self.update(0, 0, self.width(), self.height())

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
        self._set_status("Syncing...")
        cfg = self.cfg
        calendars = [c for c in cfg.get("calendars", [])
                     if c.get("enabled", True)]
        dedupe = bool(cfg.get("dedupe_sync", True))

        def worker():
            errors = []
            active = set()
            for cal in calendars:
                ctype = (cal.get("type") or "ics").lower()
                value = (cal.get("value") or "").strip()
                src = calendar_source(cal)
                active.add(src)
                name = cal.get("name") or value or ctype
                try:
                    if ctype == "google":
                        if not g_ok():
                            errors.append(name + ": Google sign-in needed")
                            continue
                        evs = g_fetch(calendar_id=value or "primary",
                                      source=src,
                                      default_color=cal.get("color"))
                    elif ctype == "apple":
                        user = cal.get("apple_user") or ""
                        pwd = cal.get("apple_pass") or ""
                        if not user or not pwd:
                            errors.append(name + ": Apple sign-in needed")
                            continue
                        evs = apple_fetch(user, pwd, value, source=src,
                                          default_color=cal.get("color"))
                    elif value and (os.path.exists(value) or value.startswith("http")):
                        evs = parse_ics(value, source=src,
                                        default_color=cal.get("color"))
                    else:
                        errors.append(name + ": address not found")
                        continue
                    merge_external(evs or {}, sources={src}, dedupe=dedupe)
                except Exception as e:
                    errors.append(name + ": " + str(e))
            # drop events of calendars that were removed from the list
            try:
                prune_sources(active)
            except Exception:
                pass
            if errors:
                print("sync error:", "; ".join(errors))
                self._set_status("Sync error")
            else:
                self._set_status("Synced " + datetime.datetime.now().strftime("%H:%M"))

        import threading
        threading.Thread(target=worker, daemon=True).start()

    # ---- geometry ----
    def _pad(self):
        return 54 if self.layout_mode == "fullwall" else 28

    def _cal_rect(self):
        w, h = self.width(), self.height()
        pad = self._pad()
        top = pad
        if self.cfg.get("show_clock", True):
            top += 104 if self.layout_mode == "fullwall" else 96
        return QRectF(pad, top, w - 2 * pad, h - top - 30)

    def _header_rect(self):
        r = self._cal_rect()
        return QRectF(r.x(), r.y(), r.width(), 30)

    def _arrow_rects(self):
        h = self._header_rect()
        size = 26
        right = QRectF(h.right() - size, h.y() - 1, size, size)
        left = QRectF(right.x() - size - 6, right.y(), size, size)
        return left, right

    def _grid(self):
        r = self._cal_rect()
        y = r.y() + 58
        cell_w = r.width() / 7.0
        cell_h = (r.bottom() - y) / 6.0
        return r.x(), y, cell_w, cell_h

    def _cell_rect(self, wi, di):
        x0, y0, cw, ch = self._grid()
        return QRectF(x0 + di * cw, y0 + wi * ch, cw, ch)

    # ---- painting ----
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        self._draw_background(p, w, h)
        if self.cfg.get("show_clock", True):
            self._draw_clock(p)
        self._draw_calendar(p)
        p.end()

    def _draw_background(self, p, w, h):
        cfg = self.cfg
        full = self.layout_mode == "fullwall"
        try:
            a = max(0.0, min(1.0, float(cfg.get("opacity", 0.0))))
        except Exception:
            a = 0.0
        # Transparent by default: no panel until the user turns it on.
        if not cfg.get("gradient_enabled", False) or a <= 0.01:
            return
        radius = 0 if full else CARD_RADIUS
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), radius, radius)
        g = QLinearGradient(0, 0, w * 0.65, h)
        g.setColorAt(0.0, _alpha(cfg.get("gradient_start", "#f3efe6"), a))
        g.setColorAt(1.0, _alpha(cfg.get("gradient_end", "#e3dccb"), a))
        p.fillPath(path, g)
        # soft accent wash in the top-left corner
        accent_hex = _accent(cfg).name()
        glow = QRadialGradient(QPointF(w * 0.12, -h * 0.05), max(w, h) * 1.05)
        glow.setColorAt(0.0, _alpha(accent_hex, 0.10 * a))
        glow.setColorAt(0.6, _alpha(accent_hex, 0.02 * a))
        glow.setColorAt(1.0, _alpha(accent_hex, 0.0))
        p.fillPath(path, glow)
        if not full:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(_ink(cfg, 34), 1))
            p.drawPath(path)

    def _draw_clock(self, p):
        cfg = self.cfg
        x, y = self._clock_offset
        if cfg.get("clock_24h", True):
            t = self.now.strftime("%H:%M")
        else:
            t = self.now.strftime("%I:%M %p").lstrip("0")
        big = 54 if self.layout_mode == "fullwall" else 44
        font = _font(cfg, big, QFont.Weight.Light, 0.5)
        p.setFont(font)
        fm = QFontMetricsF(font)
        p.setPen(_ink(cfg, 245))
        p.drawText(QPointF(x, y + fm.ascent()), t)

        d = self.now.strftime("%A, %d %B").upper()
        f2 = _font(cfg, 9, QFont.Weight.DemiBold, 1.8)
        p.setFont(f2)
        fm2 = QFontMetricsF(f2)
        p.setPen(_alpha(_accent(cfg).name(), 0.95))
        p.drawText(QPointF(x + 2, y + fm.height() + 6 + fm2.ascent()), d)

    def _draw_calendar(self, p):
        cfg = self.cfg
        if cfg.get("view", "month") == "week":
            self._draw_week(p)
            return
        accent = _accent(cfg).name()
        light_bg = _auto_light(cfg)
        full = self.layout_mode == "fullwall"
        r = self._cal_rect()

        # month title
        fh = _font(cfg, 25 if full else 21, QFont.Weight.DemiBold)
        p.setFont(fh)
        fh_m = QFontMetricsF(fh)
        month = MONTHS[self.view_month - 1]
        p.setPen(_ink(cfg, 240))
        p.drawText(QPointF(r.x() + 1, r.y() + fh_m.ascent()), month)
        fy = _font(cfg, 12, QFont.Weight.Medium)
        p.setFont(fy)
        p.setPen(_ink(cfg, 120))
        p.drawText(QPointF(r.x() + 3 + fh_m.horizontalAdvance(month) + 10,
                           r.y() + fh_m.ascent()), str(self.view_year))

        # month arrows in soft chips
        left, right = self._arrow_rects()
        for rect, glyph in ((left, "\u2039"), (right, "\u203a")):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_ink(cfg, 20))
            p.drawRoundedRect(rect, 8, 8)
            p.setFont(_font(cfg, 15, QFont.Weight.DemiBold))
            p.setPen(_ink(cfg, 190))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, glyph)

        # weekday headers
        x0, y0, cw, ch = self._grid()
        p.setFont(_font(cfg, 8, QFont.Weight.DemiBold, 1.3))
        p.setPen(_ink(cfg, 115))
        names = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
        for i, dn in enumerate(names):
            cell = QRectF(x0 + i * cw, y0 - 25, cw, 18)
            p.drawText(cell, Qt.AlignmentFlag.AlignCenter, dn)

        weeks = month_grid(self.view_year, self.view_month)
        ty_today = today()
        ribbon_font = _font(cfg, 8)
        fm_r = QFontMetricsF(ribbon_font)

        for wi in range(6):
            week = weeks[wi] if wi < len(weeks) else []
            for di in range(7):
                d = week[di] if di < len(week) else None
                cell = self._cell_rect(wi, di)
                in_month = d is not None and d.month == self.view_month
                is_today = in_month and d == ty_today
                weekend = di >= 5

                inner = cell.adjusted(3, 3, -3, -3)
                if is_today:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(_alpha(accent, 0.13))
                    p.drawRoundedRect(inner, 11, 11)
                    p.setPen(QPen(_alpha(accent, 0.75), 1.2))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(inner, 11, 11)
                elif self._hover_date is not None and d == self._hover_date:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(_ink(cfg, 12))
                    p.drawRoundedRect(inner, 11, 11)

                if d is None:
                    continue
                # day number
                num_font = _font(cfg, 10 if not full else 12,
                                 QFont.Weight.DemiBold if is_today else QFont.Weight.Medium)
                p.setFont(num_font)
                if not in_month:
                    p.setPen(_ink(cfg, 60))
                elif is_today:
                    p.setPen(QColor(accent))
                elif weekend:
                    p.setPen(_ink(cfg, 150))
                else:
                    p.setPen(_ink(cfg, 230))
                p.drawText(QPointF(cell.x() + 8, cell.y() + 17), str(d.day))
                if not in_month:
                    continue

                # task ribbons
                tasks = tasks_for(d.isoformat())
                if not tasks:
                    continue
                step = 15
                fit = max(1, int((cell.height() - 22) // step))
                show = min(len(tasks), fit)
                if len(tasks) > show:
                    show = max(1, show - 1)
                for i, t in enumerate(tasks[:show]):
                    ry = cell.y() + 21 + i * step
                    color = QColor(t.get("color") or accent)
                    if not color.isValid():
                        color = QColor(accent)
                    # On a dark wallpaper every task colour gets the same
                    # lift as the accent. The hue stays as picked.
                    if light_bg:
                        color = _brighten(color)
                    pill = QRectF(cell.x() + 5, ry, cell.width() - 10, 14)
                    p.setPen(Qt.PenStyle.NoPen)
                    fill = QColor(color)
                    fill.setAlpha(26 if t.get("done") else 40)
                    p.setBrush(fill)
                    p.drawRoundedRect(pill, 5, 5)

                    p.setFont(ribbon_font)
                    dot = QColor(color)
                    dot.setAlpha(150 if t.get("done") else 255)
                    p.setBrush(dot)
                    p.drawEllipse(QPointF(pill.x() + 6.5, pill.y() + 7), 2.4, 2.4)

                    label = t.get("title", "")
                    p.setPen(_ink(cfg, 120 if t.get("done") else 235))
                    text = fm_r.elidedText(label, Qt.TextElideMode.ElideRight,
                                           pill.width() - 14)
                    p.drawText(QPointF(pill.x() + 12, pill.y() + 10.5), text)

                if len(tasks) > show:
                    p.setFont(ribbon_font)
                    p.setPen(_ink(cfg, 115))
                    p.drawText(QPointF(cell.x() + 8, cell.bottom() - 6),
                               f"+{len(tasks) - show} more")

        # sync status
        if self.sync_status:
            p.setFont(_font(cfg, 8))
            p.setPen(_ink(cfg, 105))
            p.drawText(QPointF(r.x() + 1, self.height() - 12), self.sync_status)

    # ---- week view ----
    def _week_days(self):
        """The seven days of the shown week, Monday first."""
        start = self.week_anchor - datetime.timedelta(days=self.week_anchor.weekday())
        return [start + datetime.timedelta(days=i) for i in range(7)]

    def _week_grid(self):
        r = self._cal_rect()
        y = r.y() + 48
        return r.x(), y, r.width() / 7.0, r.bottom() - y

    def _draw_week(self, p):
        cfg = self.cfg
        accent = _accent(cfg).name()
        light_bg = _auto_light(cfg)
        r = self._cal_rect()
        days = self._week_days()

        first, last = days[0], days[-1]
        if first.month == last.month:
            title = f"{first.day} - {last.day} {MONTHS[first.month - 1]}"
        else:
            title = (f"{first.day} {MONTHS[first.month - 1]} - "
                     f"{last.day} {MONTHS[last.month - 1]}")
        fh = _font(cfg, 21, QFont.Weight.DemiBold)
        p.setFont(fh)
        fm = QFontMetricsF(fh)
        p.setPen(_ink(cfg, 240))
        p.drawText(QPointF(r.x() + 1, r.y() + fm.ascent()), title)
        fw = _font(cfg, 10, QFont.Weight.Medium)
        p.setFont(fw)
        p.setPen(_ink(cfg, 120))
        p.drawText(QPointF(r.x() + 5 + fm.horizontalAdvance(title) + 10,
                           r.y() + fm.ascent()), "week")

        left, right = self._arrow_rects()
        for rect, glyph in ((left, "\u2039"), (right, "\u203a")):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_ink(cfg, 20))
            p.drawRoundedRect(rect, 8, 8)
            p.setFont(_font(cfg, 15, QFont.Weight.DemiBold))
            p.setPen(_ink(cfg, 190))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, glyph)

        x0, y0, cw, ch = self._week_grid()
        names = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
        ty = today()
        p.setFont(_font(cfg, 8, QFont.Weight.DemiBold, 1.3))
        for i, name in enumerate(names):
            cell = QRectF(x0 + i * cw, y0 - 22, cw, 16)
            p.setPen(_ink(cfg, 150 if i >= 5 else 115))
            p.drawText(cell, Qt.AlignmentFlag.AlignCenter, name)

        ribbon = _font(cfg, 8)
        fm_r = QFontMetricsF(ribbon)
        for i, d in enumerate(days):
            cell = QRectF(x0 + i * cw, y0, cw, ch)
            inner = cell.adjusted(3, 0, -3, -4)
            if d == ty:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_alpha(accent, 0.13))
                p.drawRoundedRect(inner, 11, 11)
                p.setPen(QPen(_alpha(accent, 0.75), 1.2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(inner, 11, 11)
            elif self._hover_date == d:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_ink(cfg, 12))
                p.drawRoundedRect(inner, 11, 11)

            p.setFont(_font(cfg, 14, QFont.Weight.DemiBold if d == ty
                            else QFont.Weight.Medium))
            p.setPen(QColor(accent) if d == ty else _ink(cfg, 230))
            p.drawText(QPointF(cell.x() + 9, cell.y() + 20), str(d.day))

            tasks = tasks_for(d.isoformat())
            step = 20
            room = int((ch - 30) // step)
            show = min(len(tasks), max(0, room - (1 if len(tasks) > room else 0)))
            p.setFont(ribbon)
            for n, t in enumerate(tasks[:show]):
                ry = cell.y() + 28 + n * step
                color = QColor(t.get("color") or accent)
                if not color.isValid():
                    color = QColor(accent)
                if light_bg:
                    color = _brighten(color)
                fill = QColor(color)
                fill.setAlpha(28 if t.get("done") else 42)
                pill = QRectF(cell.x() + 5, ry, cell.width() - 10, 17)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
                p.drawRoundedRect(pill, 5, 5)
                dot = QColor(color)
                dot.setAlpha(150 if t.get("done") else 255)
                p.setBrush(dot)
                p.drawEllipse(QPointF(pill.x() + 6.5, pill.y() + 8.5), 2.4, 2.4)
                label = t.get("title", "")
                if t.get("time"):
                    label = t["time"] + " " + label
                p.setPen(_ink(cfg, 120 if t.get("done") else 235))
                p.drawText(QPointF(pill.x() + 12, pill.y() + 12),
                           fm_r.elidedText(label, Qt.TextElideMode.ElideRight,
                                           pill.width() - 16))
            if len(tasks) > show:
                p.setFont(ribbon)
                p.setPen(_ink(cfg, 115))
                p.drawText(QPointF(cell.x() + 9, cell.bottom() - 8),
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
        x0, y0, cw, ch = self._grid()
        for wi in range(6):
            for di in range(7):
                cell = self._cell_rect(wi, di)
                if cell.contains(QPointF(pos)):
                    weeks = month_grid(self.view_year, self.view_month)
                    if wi < len(weeks) and di < len(weeks[wi]):
                        d = weeks[wi][di]
                        if d.month == self.view_month:
                            return d
        return None

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        left, right = self._arrow_rects()
        if left.contains(QPointF(pos)):
            self._prev_month()
            self.update()
            return
        if right.contains(QPointF(pos)):
            self._next_month()
            self.update()
            return
        if self.cfg.get("clock_draggable", True):
            cx, cy = self._clock_offset
            f = _font(self.cfg, 44, QFont.Weight.Light)
            fm = QFontMetricsF(f)
            if cx <= pos.x() <= cx + fm.horizontalAdvance("00:00") + 20 and \
                    cy <= pos.y() <= cy + fm.height() + 26:
                self._dragging_clock = True
                self._clock_drag_start = pos - QPoint(cx, cy)
                return
        self._press_pos = pos
        self._press_global = event.globalPosition().toPoint()
        if self.layout_mode == "corner":
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        if self._dragging_clock:
            new = pos - self._clock_drag_start
            self._clock_offset = [new.x(), new.y()]
            positions = self.cfg.setdefault("clock_positions", {})
            positions[self._clock_key()] = list(self._clock_offset)
            self.cfg["clock_pos"] = list(self._clock_offset)
            save_config(self.cfg)
            self.update()
            return
        hover = self._date_at(pos)
        if hover != self._hover_date:
            self._hover_date = hover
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
        self._hover_date = None
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging_clock = False
        if self._dragging_window:
            self._dragging_window = False
            self._snap_window()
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
        self.update()

    def open_from_tray(self):
        self._user_hidden = False
        self._quiet_until = time.time() + 20
        if self.layout_mode == "tray":
            self.layout_mode = "corner"
            self.cfg["layout"] = "corner"
        self.show()
        self.raise_()
        self.activateWindow()
        self.update()
