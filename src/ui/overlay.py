"""Main transparent desktop overlay window."""
import datetime

from PyQt6.QtCore import Qt, QTimer, QRect, QPoint, QSize
from PyQt6.QtGui import (QPainter, QColor, QFont, QPen, QBrush,
                         QFontMetrics, QCursor)
from PyQt6.QtWidgets import (QWidget, QApplication, QDialog, QVBoxLayout,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QComboBox, QListWidget, QListWidgetItem,
                             QMessageBox)

import sys, os, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import load as load_config, save as save_config
from storage import merge_external
from integrations.google_calendar import is_available, fetch_events
from storage import tasks_for, set_tasks, add_task, delete_task
from calendar_model import month_grid, MONTHS, DAYS, today, format_time
from win.desktop_parent import parent_to_desktop


class TaskDialog(QDialog):
    def __init__(self, parent, date_str):
        super().__init__(parent)
        self.date_str = date_str
        self.setWindowTitle("Edit tasks - " + date_str)
        self.setMinimumWidth(360)
        v = QVBoxLayout(self)
        self.listw = QListWidget()
        v.addWidget(self.listw)
        row = QHBoxLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText("New task title")
        row.addWidget(self.title)
        self.color = QComboBox()
        cfg = load_config()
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
                txt = t["time"] + "  " + txt
            self.listw.addItem(txt)

    def _add(self):
        title = self.title.text().strip()
        if not title:
            return
        add_task(self.date_str, {"title": title, "color": self.color.currentText(),
                                 "time": "", "done": False})
        self.title.clear()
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
        self._drag = None
        self._setup_window()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._sync_all)
        self._sync_timer.start(self.cfg.get("sync_interval_minutes", 15) * 60 * 1000)
        QTimer.singleShot(2000, self._sync_all)
        if desktop_mode:
            parent_to_desktop(int(self.winId()))
        self.showFullScreen()
        # click-through by default
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_edit_mode(self, on):
        self.edit_mode = on
        if on:
            # raise to top, interactive
            from PyQt6.QtCore import Qt as _Qt
            self.setWindowFlags(
                _Qt.WindowType.FramelessWindowHint |
                _Qt.WindowType.Tool |
                _Qt.WindowType.WindowStaysOnTopHint)
            self.setAttribute(_Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            self.show()
            self.raise_()
            self.activateWindow()
        else:
            from PyQt6.QtCore import Qt as _Qt
            self.setWindowFlags(
                _Qt.WindowType.FramelessWindowHint |
                _Qt.WindowType.Tool |
                _Qt.WindowType.WindowStaysOnBottomHint)
            self.setAttribute(_Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            parent_to_desktop(int(self.winId()))
            self.showFullScreen()
        self.update()

    def _setup_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnBottomHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.CursorShape.ArrowCursor)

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

    def _tick(self):
        self.now = datetime.datetime.now()
        if not self.cfg.get("show_on_desktop_only", True):
            self.update(20, 20, 420, 130)
            return
        if self._is_desktop_foreground() or self.edit_mode:
            self.update(20, 20, 420, 130)
            # full repaint occasionally? keep calendar static; update on changes

    def _sync_all(self):
        def worker():
            try:
                from integrations.google_calendar import is_available as g_ok, fetch_events as g_fetch
                if g_ok():
                    evs = g_fetch()
                    if evs:
                        merge_external(evs)
                from integrations.ical import parse_ics
                import os
                ics = self.cfg.get("ics_path")
                if ics and os.path.exists(ics):
                    merge_external(parse_ics(ics))
            except Exception as e:
                print("sync error:", e)
        threading.Thread(target=worker, daemon=True).start()

    def _sync_google(self):
        self._sync_all()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        # clock + date (top-left classy)
        if self.cfg.get("show_clock", True):
            self._draw_clock(p, 40, 40)
        # calendar (center-ish, right side)
        self._draw_calendar(p, w, h)
        p.end()

    def _draw_clock(self, p, x, y):
        t = self.now.strftime("%H:%M")
        d = self.now.strftime("%A, %d %B %Y")
        font = QFont("Segoe UI", 46, QFont.Weight.Light)
        p.setFont(font)
        p.setPen(QColor(255, 255, 255, 230))
        p.drawText(x, y + 50, t)
        f2 = QFont("Segoe UI", 14, QFont.Weight.Normal)
        p.setFont(f2)
        p.setPen(QColor(255, 255, 255, 170))
        p.drawText(x, y + 80, d)

    def _draw_calendar(self, p, w, h):
        # month header
        title = f"{MONTHS[self.view_month-1]}  {self.view_year}"
        fh = QFont("Segoe UI", 22, QFont.Weight.DemiBold)
        p.setFont(fh)
        p.setPen(QColor(255, 255, 255, 220))
        # place calendar on right half
        cal_w = min(720, w // 2)
        cal_h = min(520, h - 120)
        cx = w - cal_w - 40
        cy = 90
        p.drawText(cx, cy, title)
        # day headers
        cell_w = cal_w // 7
        cell_h = (cal_h - 40) // 6
        hy = cy + 24
        fday = QFont("Segoe UI", 10, QFont.Weight.Medium)
        p.setFont(fday)
        p.setPen(QColor(255, 255, 255, 150))
        for i, dn in enumerate(DAYS):
            p.drawText(cx + i*cell_w + 6, hy + 14, dn)
        # grid
        weeks = month_grid(self.view_year, self.view_month)
        ty = today()
        y0 = hy + 24
        for wi, week in enumerate(weeks):
            for di, d in enumerate(week):
                if d.month != self.view_month:
                    # dimmed day from adjacent month
                    p.setPen(QColor(255, 255, 255, 60))
                    fn = QFont("Segoe UI", 11)
                    p.setFont(fn)
                    p.drawText(x + 8, y + 18, str(d.day))
                    continue
                x = cx + di*cell_w
                y = y0 + wi*cell_h
                # cell bg subtle
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255,255,255, 18))
                p.drawRoundedRect(x+2, y+2, cell_w-4, cell_h-4, 6, 6)
                # day number
                p.setPen(QColor(255,255,255, 200))
                fn = QFont("Segoe UI", 11, QFont.Weight.Medium)
                p.setFont(fn)
                p.drawText(x+8, y+18, str(d.day))
                if d == ty:
                    p.setPen(QPen(QColor(self.cfg["accent"]), 2))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(x+2, y+2, cell_w-4, cell_h-4, 6, 6)
                # tasks
                ds = d.isoformat()
                tasks = tasks_for(ds)
                ty2 = y + 24
                for ti, t in enumerate(tasks[:3]):
                    col = QColor(t.get("color", self.cfg["accent"]))
                    col.setAlpha(150)
                    p.setBrush(col)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawRoundedRect(x+6, ty2, cell_w-12, 14, 3, 3)
                    p.setPen(QColor(255,255,255, 230))
                    ft = QFont("Segoe UI", 8)
                    p.setFont(ft)
                    p.drawText(x+8, ty2+11, t.get("title","")[:18])
                    ty2 += 16
                if len(tasks) > 3:
                    p.setPen(QColor(255,255,255, 140))
                    p.setFont(QFont("Segoe UI", 8))
                    p.drawText(x+8, ty2+10, f"+{len(tasks)-3} more")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            # map click to day
            pos = event.position().toPoint()
            self._handle_click(pos)

    def _handle_click(self, pos):
        w, h = self.width(), self.height()
        cal_w = min(720, w // 2)
        cal_h = min(520, h - 120)
        cx = w - cal_w - 40
        cy = 90
        cell_w = cal_w // 7
        cell_h = (cal_h - 40) // 6
        hy = cy + 24
        y0 = hy + 24
        for wi in range(6):
            for di in range(7):
                x = cx + di*cell_w
                y = y0 + wi*cell_h
                if x <= pos.x() <= x+cell_w and y <= pos.y() <= y+cell_h:
                    weeks = month_grid(self.view_year, self.view_month)
                    if wi < len(weeks) and di < len(weeks[wi]):
                        d = weeks[wi][di]
                        if d.month == self.view_month:
                            dlg = TaskDialog(self, d.isoformat())
                            dlg.exec()
                            self.update()
                            return

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.edit_mode:
                self.set_edit_mode(False)
                return
            self.close()
        elif event.modifiers() == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            if event.key() == Qt.Key.Key_Right:
                self._next_month()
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
