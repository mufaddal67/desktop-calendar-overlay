"""Desktop calendar overlay window with multiple layouts."""
import datetime, os

from PyQt6.QtCore import Qt, QTimer, QRect, QPoint
from PyQt6.QtGui import (QPainter, QColor, QFont, QPen, QBrush)
from PyQt6.QtWidgets import (QWidget, QApplication, QDialog, QVBoxLayout,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QComboBox, QListWidget, QListWidgetItem,
                             QScrollArea, QFrame, QSizePolicy)

import sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import load as load_config, save as save_config
from storage import merge_external, tasks_for, set_tasks, add_task, delete_task
from calendar_model import month_grid, MONTHS, DAYS, today
from integrations.google_calendar import is_available as g_ok, fetch_events as g_fetch
from integrations.ical import parse_ics


def _font(cfg, size, weight=QFont.Weight.Normal):
    f = QFont(cfg.get("font_family", "Segoe UI"), int(size * cfg.get("font_scale", 1.0)), weight)
    return f


class DayDetailDialog(QDialog):
    def __init__(self, parent, date_str, cfg):
        super().__init__(parent)
        self.date_str = date_str
        self.cfg = cfg
        self.setWindowTitle("Tasks - " + date_str)
        self.setMinimumSize(460, 400)
        v = QVBoxLayout(self)
        self.listw = QListWidget()
        v.addWidget(self.listw)
        # add row
        row = QHBoxLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText("New task title")
        row.addWidget(self.title)
        self.time = QLineEdit()
        self.time.setPlaceholderText("HH:MM")
        self.time.setFixedWidth(70)
        row.addWidget(self.time)
        self.color = QComboBox()
        for c in cfg["task_colors"]:
            self.color.addItem(c)
        row.addWidget(self.color)
        add = QPushButton("Add")
        add.clicked.connect(self._add)
        row.addWidget(add)
        v.addLayout(row)
        delb = QPushButton("Delete selected")
        delb.clicked.connect(self._del)
        v.addWidget(delb)
        self._refresh()

    def _refresh(self):
        self.listw.clear()
        for t in tasks_for(self.date_str):
            txt = t.get("title", "")
            if t.get("time"):
                txt = f"{t['time']}  -  {txt}"
            item = QListWidgetItem(txt)
            item.setForeground(QColor(t.get("color", self.cfg["accent"])))
            self.listw.addItem(item)

    def _add(self):
        title = self.title.text().strip()
        if not title:
            return
        add_task(self.date_str, {"title": title, "color": self.color.currentText(),
                                 "time": self.time.text().strip(), "done": False})
        self.title.clear()
        self.time.clear()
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
        self._dragging_window = False
        self._drag_offset = QPoint()
        self._dragging_clock = False
        self._clock_offset = self.cfg.get("clock_pos")
        if self._clock_offset is None:
            self._clock_offset = [40, 40]
        self._window_offset = self.cfg.get("window_pos")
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

    def _setup_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

    def _apply_layout(self, initial=False):
        mode = self.layout_mode
        if mode == "fullwall":
            try:
                from win.desktop_parent import parent_to_desktop
                parent_to_desktop(int(self.winId()))
            except Exception:
                pass
            self.showFullScreen()
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        elif mode == "corner":
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            self.resize(460, 360)
            if self._window_offset:
                self.move(self._window_offset[0], self._window_offset[1])
            else:
                # top-right of primary screen
                screen = QApplication.primaryScreen().geometry()
                self.move(screen.width() - 480, 20)
            self.show()
        elif mode == "tray":
            # hidden until clicked
            self.hide()

    def set_layout(self, mode):
        self.layout_mode = mode
        self.cfg["layout"] = mode
        save_config(self.cfg)
        # reset flags
        if mode == "fullwall":
            try:
                from win.desktop_parent import parent_to_desktop
                parent_to_desktop(int(self.winId()))
            except Exception:
                pass
            self.showFullScreen()
        elif mode == "corner":
            self.showNormal()
            self.resize(460, 360)
            self.show()
        elif mode == "tray":
            self.hide()

    def set_edit_mode(self, on):
        self.edit_mode = on
        if self.layout_mode == "fullwall":
            if on:
                self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
                self.raise_()
                self.activateWindow()
            else:
                self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.update()

    def _tick(self):
        self.now = datetime.datetime.now()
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

    def _sync_all(self):
        def worker():
            try:
                if g_ok():
                    evs = g_fetch()
                    if evs:
                        merge_external(evs)
                import os
                ics = self.cfg.get("ics_path")
                if ics:
                    if os.path.exists(ics) or ics.startswith("http"):
                        from integrations.ical import parse_ics
                        merge_external(parse_ics(ics, source="ical",
                                                default_color=self.cfg.get("source_colors", {}).get("ical")))
                url = self.cfg.get("ics_url")
                if url:
                    from integrations.ical import parse_ics
                    # guess source from url
                    src = "outlook" if "outlook" in url.lower() else "ical"
                    merge_external(parse_ics(url, source=src,
                                            default_color=self.cfg.get("source_colors", {}).get(src)))
            except Exception as e:
                print("sync error:", e)
        threading.Thread(target=worker, daemon=True).start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if self.cfg.get("show_clock", True):
            self._draw_clock(p, self._clock_offset[0], self._clock_offset[1])
        self._draw_calendar(p, w, h)
        p.end()

    def _draw_clock(self, p, x, y):
        cfg = self.cfg
        t = self.now.strftime("%H:%M")
        d = self.now.strftime("%A, %d %B %Y")
        font = _font(cfg, 46, QFont.Weight.Light)
        p.setFont(font)
        p.setPen(QColor(255, 255, 255, 230))
        p.drawText(x, y + 50, t)
        f2 = _font(cfg, 14)
        p.setFont(f2)
        p.setPen(QColor(255, 255, 255, 170))
        p.drawText(x, y + 80, d)

    def _calendar_geometry(self, w, h):
        if self.layout_mode == "fullwall":
            cal_w = w - 80
            cal_h = h - 160
            cx = 40
            cy = 90
        else:
            cal_w = min(420, w - 40)
            cal_h = min(320, h - 120)
            cx = 20
            cy = 90
        cell_w = max(20, cal_w // 7)
        cell_h = max(20, (cal_h - 40) // 6)
        return cal_w, cal_h, cx, cy, cell_w, cell_h

    def _draw_calendar(self, p, w, h):
        cfg = self.cfg
        cal_w, cal_h, cx, cy, cell_w, cell_h = self._calendar_geometry(w, h)
        title = f"{MONTHS[self.view_month-1]}  {self.view_year}"
        fh = _font(cfg, 22 if self.layout_mode != "fullwall" else 28, QFont.Weight.DemiBold)
        p.setFont(fh)
        p.setPen(QColor(255, 255, 255, 220))
        p.drawText(cx, cy - 10 if self.layout_mode == "fullwall" else cy, title)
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
                    fn = _font(cfg, 11)
                    p.setFont(fn)
                    p.drawText(x + 8, y + 18, str(d.day))
                    continue
                # cell bg
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 18))
                p.drawRoundedRect(x + 2, y + 2, cell_w - 4, cell_h - 4, 6, 6)
                # day number
                p.setPen(QColor(255, 255, 255, 200))
                fn = _font(cfg, 11, QFont.Weight.Medium)
                p.setFont(fn)
                p.drawText(x + 8, y + 18, str(d.day))
                if d == ty_today:
                    p.setPen(QPen(QColor(cfg["accent"]), 2))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(x + 2, y + 2, cell_w - 4, cell_h - 4, 6, 6)
                # tasks as ribbons
                ds = d.isoformat()
                tasks = tasks_for(ds)
                ty2 = y + 26
                max_ribbons = 4 if self.layout_mode == "fullwall" else 3
                for t in tasks[:max_ribbons]:
                    col = QColor(t.get("color", cfg["accent"]))
                    col.setAlpha(170)
                    p.setBrush(col)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawRoundedRect(x + 6, ty2, cell_w - 12, 14, 3, 3)
                    p.setPen(QColor(255, 255, 255, 235))
                    ft = _font(cfg, 8)
                    p.setFont(ft)
                    p.drawText(x + 8, ty2 + 11, t.get("title", "")[: max(6, (cell_w - 16) // 6)])
                    ty2 += 16
                if len(tasks) > max_ribbons:
                    p.setPen(QColor(255, 255, 255, 140))
                    p.setFont(_font(cfg, 8))
                    p.drawText(x + 8, ty2 + 10, f"+{len(tasks) - max_ribbons} more")

    # ---- mouse handling ----
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            # clock drag?
            if self.cfg.get("clock_draggable", True):
                cx, cy = self._clock_offset
                if cx <= pos.x() <= cx + 300 and cy <= pos.y() <= cy + 90:
                    self._dragging_clock = True
                    self._clock_drag_start = pos - QPoint(cx, cy)
                    return
            # window drag in corner mode (on background)
            if self.layout_mode == "corner":
                self._dragging_window = True
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                return
            # day click
            self._handle_day_click(pos)

    def mouseMoveEvent(self, event):
        if self._dragging_clock:
            new = event.position().toPoint() - self._clock_drag_start
            self._clock_offset = [new.x(), new.y()]
            self.cfg["clock_pos"] = self._clock_offset
            save_config(self.cfg)
            self.update()
            return
        if self._dragging_window:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self.cfg["window_pos"] = [self.x(), self.y()]
            save_config(self.cfg)
            return

    def mouseReleaseEvent(self, event):
        self._dragging_clock = False
        self._dragging_window = False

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

    def open_from_tray(self):
        if self.layout_mode == "tray":
            self.layout_mode = "corner"
        self.show()
        self.raise_()
        self.activateWindow()
        self.update()
