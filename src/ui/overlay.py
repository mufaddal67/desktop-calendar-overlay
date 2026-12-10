"""Desktop calendar overlay window with multiple layouts."""
import datetime, os, sys

from PyQt6.QtCore import Qt, QTimer, QRect, QPoint, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import (QPainter, QColor, QFont, QPen, QLinearGradient, QPixmap)
from PyQt6.QtWidgets import (QWidget, QApplication, QDialog, QVBoxLayout,
                             QHBoxLayout, QLineEdit, QPushButton,
                             QComboBox, QListWidget, QListWidgetItem,
                             QColorDialog)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (load as load_config, save as save_config,
                    calendar_source)
from storage import (merge_external, prune_sources, tasks_for, add_task,
                     delete_task, update_task)
from calendar_model import month_grid, MONTHS, DAYS, today
from integrations.google_calendar import is_available as g_ok, fetch_events as g_fetch
from integrations.ical import parse_ics


def _font(cfg, size, weight=QFont.Weight.Normal):
    f = QFont(cfg.get("font_family", "Segoe UI"), int(size * cfg.get("font_scale", 1.0)), weight)
    return f


def _parent_fullwall(widget):
    """Place the widget on the desktop wallpaper for the current OS."""
    if sys.platform == "darwin":
        try:
            from desktop_parent import set_desktop_level
            set_desktop_level(widget)
        except Exception:
            try:
                from mac.desktop_parent import set_desktop_level
                set_desktop_level(widget)
            except Exception:
                pass
    else:
        try:
            from win.desktop_parent import parent_to_desktop
            parent_to_desktop(int(widget.winId()))
        except Exception:
            pass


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
    def __init__(self, parent, date_str, cfg):
        super().__init__(parent)
        self.date_str = date_str
        self.cfg = cfg
        self._loading = False
        self.setWindowTitle("Tasks - " + date_str)
        self.setMinimumSize(480, 420)
        v = QVBoxLayout(self)
        self.listw = QListWidget()
        self.listw.itemChanged.connect(self._item_changed)
        self.listw.itemSelectionChanged.connect(self._load_selected)
        v.addWidget(self.listw)
        # add / edit row
        row = QHBoxLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText("Task title")
        row.addWidget(self.title)
        self.time = QLineEdit()
        self.time.setPlaceholderText("HH:MM")
        self.time.setFixedWidth(70)
        row.addWidget(self.time)
        self.color = QComboBox()
        for c in cfg["task_colors"]:
            self.color.addItem(c)
        row.addWidget(self.color)
        v.addLayout(row)
        btns = QHBoxLayout()
        add = QPushButton("Add")
        add.clicked.connect(self._add)
        btns.addWidget(add)
        upd = QPushButton("Update selected")
        upd.clicked.connect(self._update)
        btns.addWidget(upd)
        delb = QPushButton("Delete selected")
        delb.clicked.connect(self._del)
        btns.addWidget(delb)
        btns.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        btns.addWidget(close)
        btns.addWidget(cancel)
        v.addLayout(btns)
        self._refresh()

    def _refresh(self):
        self._loading = True
        self.listw.clear()
        for t in tasks_for(self.date_str):
            txt = t.get("title", "")
            if t.get("time"):
                txt = f"{t['time']}  -  {txt}"
            item = QListWidgetItem(txt)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if t.get("done") else Qt.CheckState.Unchecked)
            item.setForeground(QColor(t.get("color", self.cfg["accent"])))
            if t.get("source"):
                item.setToolTip("From: " + str(t.get("source")))
            self.listw.addItem(item)
        self._loading = False

    def _item_changed(self, item):
        if self._loading:
            return
        idx = self.listw.row(item)
        update_task(self.date_str, idx, done=(item.checkState() == Qt.CheckState.Checked))

    def _load_selected(self):
        if self._loading:
            return
        idx = self.listw.currentRow()
        tasks = tasks_for(self.date_str)
        if 0 <= idx < len(tasks):
            t = tasks[idx]
            self.title.setText(t.get("title", ""))
            self.time.setText(t.get("time", ""))
            self.color.setCurrentText(t.get("color", self.cfg["accent"]))

    def _add(self):
        title = self.title.text().strip()
        if not title:
            return
        add_task(self.date_str, {"title": title, "color": self.color.currentText(),
                                 "time": self.time.text().strip(), "done": False})
        self.title.clear()
        self.time.clear()
        self._refresh()

    def _update(self):
        idx = self.listw.currentRow()
        title = self.title.text().strip()
        if idx < 0 or not title:
            return
        update_task(self.date_str, idx, title=title,
                    time=self.time.text().strip(),
                    color=self.color.currentText())
        self._refresh()

    def _del(self):
        idx = self.listw.currentRow()
        if idx >= 0:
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
        self.desktop_mode = desktop_mode
        self.layout_mode = self.cfg.get("layout", "corner")
        self.status_callback = None
        self.sync_status = ""
        self._dragging_window = False
        self._drag_offset = QPoint()
        self._dragging_clock = False
        self._clock_offset = self.cfg.get("clock_pos") or [40, 40]
        self._window_offset = self.cfg.get("window_pos")
        self._press_pos = None
        self._press_global = None
        self._faded = False
        self._anim = None
        self._last_status = None
        self._setup_window()
        self._apply_layout(initial=True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._sync_all)
        self._sync_timer.start(self.cfg.get("sync_interval_minutes", 15) * 60 * 1000)
        QTimer.singleShot(2000, self._sync_all)
        self.update()

    # ---- window setup ----
    def _setup_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

    def _screen(self):
        screens = QApplication.screens()
        idx = self.cfg.get("screen_index", 0) or 0
        if 0 <= idx < len(screens):
            return screens[idx]
        return QApplication.primaryScreen()

    def _apply_layout(self, initial=False):
        mode = self.layout_mode
        if mode == "fullwall":
            self.showFullScreen()
            _parent_fullwall(self)
            clickable = bool(self.cfg.get("fullwall_clickable", False))
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                               not (clickable or self.edit_mode))
        elif mode == "corner":
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            self.resize(460, 440)
            if self._window_offset:
                self.move(self._window_offset[0], self._window_offset[1])
            else:
                geo = self._screen().availableGeometry()
                self.move(geo.right() - 480, geo.top() + 20)
            self.show()
        elif mode == "tray":
            self.hide()

    def set_layout(self, mode):
        self.layout_mode = mode
        self.cfg["layout"] = mode
        save_config(self.cfg)
        self.apply_settings(self.cfg)

    def apply_settings(self, cfg=None):
        """Use a saved settings dict at once: layout, colours, timers."""
        if cfg:
            self.cfg = cfg
        self.layout_mode = self.cfg.get("layout", "corner")
        self._clock_offset = self.cfg.get("clock_pos") or [40, 40]
        self._window_offset = self.cfg.get("window_pos")
        self._sync_timer.start(max(1, int(self.cfg.get("sync_interval_minutes", 15))) * 60 * 1000)
        if self.layout_mode in ("fullwall", "corner"):
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            self.showNormal()
            self._apply_layout()
        elif self.layout_mode == "tray":
            self.hide()
        self._faded = False
        self.update()

    def set_edit_mode(self, on):
        self.edit_mode = on
        if self.layout_mode == "fullwall":
            clickable = bool(self.cfg.get("fullwall_clickable", False))
            if on or clickable:
                self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
                self.raise_()
                self.activateWindow()
            else:
                self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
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
        if self.cfg.get("show_on_desktop_only", True) and self.layout_mode == "fullwall":
            if not self._is_desktop_foreground() and not self.edit_mode:
                return
        self.update(0, 0, self.width(), self.height())

    def _is_desktop_foreground(self):
        try:
            import ctypes
            u = ctypes.windll.user32
            hwnd = u.GetForegroundWindow()
            buf = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, buf, 256)
            name = buf.value.lower()
            return name in ("progman", "workerw", "shell_traywnd") or hwnd == 0
        except Exception:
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
                            errors.append(name + ": no credentials.json")
                            continue
                        evs = g_fetch(calendar_id=value or "primary",
                                      source=src,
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

    # ---- painting ----
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        self._draw_background(p, w, h)
        if self.cfg.get("show_clock", True):
            self._draw_clock(p, self._clock_offset[0], self._clock_offset[1])
        self._draw_calendar(p, w, h)
        if self.sync_status:
            p.setFont(_font(self.cfg, 8))
            p.setPen(QColor(255, 255, 255, 120))
            p.drawText(12, h - 8, self.sync_status)
        p.end()

    def _draw_background(self, p, w, h):
        cfg = self.cfg
        if not cfg.get("gradient_enabled", True):
            return
        c1 = QColor(cfg.get("gradient_start", "#232844"))
        c2 = QColor(cfg.get("gradient_end", "#10121c"))
        try:
            a = max(0.0, min(1.0, float(cfg.get("opacity", 0.72))))
        except Exception:
            a = 0.72
        c1.setAlphaF(a)
        c2.setAlphaF(a)
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0.0, c1)
        g.setColorAt(1.0, c2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        if self.layout_mode == "fullwall":
            p.drawRect(0, 0, w, h)
        else:
            p.drawRoundedRect(0, 0, w, h, 14, 14)

    def _draw_clock(self, p, x, y):
        cfg = self.cfg
        if cfg.get("clock_24h", True):
            t = self.now.strftime("%H:%M")
        else:
            t = self.now.strftime("%I:%M %p").lstrip("0")
        d = self.now.strftime("%A, %d %B %Y")
        font = _font(cfg, 40 if self.layout_mode != "fullwall" else 46, QFont.Weight.Light)
        p.setFont(font)
        p.setPen(QColor(255, 255, 255, 230))
        p.drawText(x, y + 44, t)
        f2 = _font(cfg, 13)
        p.setFont(f2)
        p.setPen(QColor(255, 255, 255, 170))
        p.drawText(x, y + 68, d)

    def _calendar_geometry(self, w, h):
        has_clock = self.cfg.get("show_clock", True)
        if self.layout_mode == "fullwall":
            cal_w = w - 80
            cx = 40
            cy = 170 if has_clock else 60
            cal_h = h - cy - 60
        else:
            cal_w = min(420, w - 40)
            cx = 20
            cy = 136 if has_clock else 20
            cal_h = h - cy - 20
        cell_w = max(20, cal_w // 7)
        cell_h = max(20, (cal_h - 40) // 6)
        return cal_w, cal_h, cx, cy, cell_w, cell_h

    def _arrow_rects(self, w, h):
        cal_w, cal_h, cx, cy, cell_w, cell_h = self._calendar_geometry(w, h)
        fullwall = self.layout_mode == "fullwall"
        ty = (cy - 10 if fullwall else cy)
        size = 26
        y = ty - 20
        right = QRect(int(cx + cal_w - size), int(y), size, size)
        left = QRect(int(cx + cal_w - 2 * size - 6), int(y), size, size)
        return left, right

    def _draw_calendar(self, p, w, h):
        cfg = self.cfg
        cal_w, cal_h, cx, cy, cell_w, cell_h = self._calendar_geometry(w, h)
        title = f"{MONTHS[self.view_month-1]}  {self.view_year}"
        fh = _font(cfg, 22 if self.layout_mode != "fullwall" else 28, QFont.Weight.DemiBold)
        p.setFont(fh)
        p.setPen(QColor(255, 255, 255, 220))
        p.drawText(cx, cy - 10 if self.layout_mode == "fullwall" else cy, title)
        # month arrows
        left, right = self._arrow_rects(w, h)
        p.setFont(_font(cfg, 16, QFont.Weight.DemiBold))
        p.setPen(QColor(255, 255, 255, 170))
        p.drawText(left, Qt.AlignmentFlag.AlignCenter, "‹")
        p.drawText(right, Qt.AlignmentFlag.AlignCenter, "›")
        hy = cy + (10 if self.layout_mode == "fullwall" else 24)
        # day headers
        fday = _font(cfg, 10, QFont.Weight.Medium)
        p.setFont(fday)
        p.setPen(QColor(255, 255, 255, 150))
        for i, dn in enumerate(DAYS):
            p.drawText(cx + i * cell_w + 6, hy + 14, dn)
        weeks = month_grid(self.view_year, self.view_month)
        ty_today = today()
        y0 = hy + 24
        for wi, week in enumerate(weeks):
            for di, d in enumerate(week):
                x = cx + di * cell_w
                y = y0 + wi * cell_h
                if d.month != self.view_month:
                    p.setPen(QColor(255, 255, 255, 60))
                    p.setFont(_font(cfg, 11))
                    p.drawText(x + 8, y + 18, str(d.day))
                    continue
                # cell bg
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 18))
                p.drawRoundedRect(x + 2, y + 2, cell_w - 4, cell_h - 4, 6, 6)
                # day number
                p.setPen(QColor(255, 255, 255, 200))
                p.setFont(_font(cfg, 11, QFont.Weight.Medium))
                p.drawText(x + 8, y + 18, str(d.day))
                if d == ty_today:
                    p.setPen(QPen(QColor(cfg["accent"]), 2))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(x + 2, y + 2, cell_w - 4, cell_h - 4, 6, 6)
                # tasks as ribbons
                tasks = tasks_for(d.isoformat())
                ty2 = y + 26
                max_ribbons = 4 if self.layout_mode == "fullwall" else 3
                for t in tasks[:max_ribbons]:
                    col = QColor(t.get("color", cfg["accent"]))
                    col.setAlpha(170)
                    p.setBrush(col)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawRoundedRect(x + 6, ty2, cell_w - 12, 14, 3, 3)
                    p.setPen(QColor(255, 255, 255, 235))
                    p.setFont(_font(cfg, 8))
                    label = t.get("title", "")[: max(6, (cell_w - 16) // 6)]
                    if t.get("done"):
                        label = "✓ " + label
                    p.drawText(x + 8, ty2 + 11, label)
                    ty2 += 16
                if len(tasks) > max_ribbons:
                    p.setPen(QColor(255, 255, 255, 140))
                    p.setFont(_font(cfg, 8))
                    p.drawText(x + 8, ty2 + 10, f"+{len(tasks) - max_ribbons} more")

    # ---- colour pickers ----
    def pick_color(self, key, title):
        cur = QColor(self.cfg.get(key, "#ffffff"))
        col = QColorDialog.getColor(cur, None, title)
        if col.isValid():
            self.cfg[key] = col.name()
            save_config(self.cfg)
            self.update()

    def pick_from_screen(self, key, title):
        dlg = ScreenEyedropper(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.color and dlg.color.isValid():
            self.cfg[key] = dlg.color.name()
            save_config(self.cfg)
            self.update()

    # ---- mouse handling ----
    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        left, right = self._arrow_rects(self.width(), self.height())
        if left.contains(pos):
            self._prev_month()
            self.update()
            return
        if right.contains(pos):
            self._next_month()
            self.update()
            return
        if self.cfg.get("clock_draggable", True):
            cx, cy = self._clock_offset
            if cx <= pos.x() <= cx + 300 and cy <= pos.y() <= cy + 90:
                self._dragging_clock = True
                self._clock_drag_start = pos - QPoint(cx, cy)
                return
        self._press_pos = pos
        self._press_global = event.globalPosition().toPoint()
        if self.layout_mode == "corner":
            self._drag_offset = self._press_global - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._dragging_clock:
            new = event.position().toPoint() - self._clock_drag_start
            self._clock_offset = [new.x(), new.y()]
            self.cfg["clock_pos"] = self._clock_offset
            save_config(self.cfg)
            self.update()
            return
        if self._press_global is None:
            return
        delta = event.globalPosition().toPoint() - self._press_global
        if self.layout_mode == "corner" and (self._dragging_window or delta.manhattanLength() > 4):
            self._dragging_window = True
            self.move(event.globalPosition().toPoint() - self._drag_offset)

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
        w, h = self.width(), self.height()
        cal_w, cal_h, cx, cy, cell_w, cell_h = self._calendar_geometry(w, h)
        hy = cy + (10 if self.layout_mode == "fullwall" else 24)
        y0 = hy + 24
        for wi in range(6):
            for di in range(7):
                x = cx + di * cell_w
                y = y0 + wi * cell_h
                if x <= pos.x() <= x + cell_w and y <= pos.y() <= y + cell_h:
                    weeks = month_grid(self.view_year, self.view_month)
                    if wi < len(weeks) and di < len(weeks[wi]):
                        d = weeks[wi][di]
                        if d.month == self.view_month:
                            dlg = DayDetailDialog(self, d.isoformat(), self.cfg)
                            dlg.exec()
                            self.update()
                            return

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.edit_mode:
                self.set_edit_mode(False)
                return
            if self.layout_mode == "tray":
                self.hide()
                return
            self.close()
        if event.key() == Qt.Key.Key_Right:
            self._next_month()
            self.update()
        elif event.key() == Qt.Key.Key_Left:
            self._prev_month()
            self.update()

    def _next_month(self):
        if self.view_month == 12:
            self.view_month = 1
            self.view_year += 1
        else:
            self.view_month += 1

    def _prev_month(self):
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
        if self.layout_mode == "tray":
            self.layout_mode = "corner"
        self.show()
        self.raise_()
        self.activateWindow()
        self.update()
