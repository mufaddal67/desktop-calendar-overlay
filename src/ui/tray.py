"""Tray icon and its menu.

Every menu choice goes through one place (TrayController.change): it updates
the live calendar, saves the settings file, and refreshes an open Settings
window, so the three never disagree. The ticks in the menu are read again
from the live settings each time the menu opens.

Mouse on the tray icon:
  left click    show the calendar (tray layout: open or close it)
  double click  open Settings
  middle click  turn edit mode on or off
  right click   this menu
"""
import datetime
import sys

from PyQt6.QtCore import QObject, QRect, Qt, QTimer
from PyQt6.QtGui import (QAction, QActionGroup, QColor, QFont, QIcon,
                         QPainter, QPixmap)
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from config import save as save_config
from ui import startup
from ui.theme import DEFAULT_ACCENT, settings_qss
from version import __app_name__

LAYOUTS = (("corner", "Corner widget"), ("fullwall", "Full wallpaper"),
           ("tray", "Tray only"))
VIEWS = (("month", "Month"), ("week", "Week"))
STRENGTHS = ((0.0, "Off"), (0.2, "Light (20%)"), (0.38, "Medium (38%)"),
             (0.55, "Strong (55%)"), (0.75, "Solid (75%)"))
OPACITIES = ((1.0, "Solid (100%)"), (0.85, "85%"), (0.7, "70%"),
             (0.55, "55%"), (0.4, "Faint (40%)"))


def tray_icon(accent=DEFAULT_ACCENT, day=None):
    """A small calendar page with today's date on it."""
    day = day or datetime.date.today().day
    size = 64
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffffff"))
    p.drawRoundedRect(6, 8, 52, 50, 12, 12)
    p.setBrush(QColor(accent) if QColor(accent).isValid() else QColor(DEFAULT_ACCENT))
    p.drawRoundedRect(6, 8, 52, 16, 12, 12)
    p.drawRect(6, 16, 52, 8)
    p.setPen(QColor("#111318"))
    f = QFont("Segoe UI" if sys.platform == "win32" else "Helvetica Neue")
    f.setPixelSize(28)
    f.setWeight(QFont.Weight.Bold)
    p.setFont(f)
    p.drawText(QRect(6, 23, 52, 34), Qt.AlignmentFlag.AlignCenter, str(day))
    p.end()
    return QIcon(pm)


class TrayController(QObject):
    def __init__(self, app, overlay, open_settings, check_for_updates):
        super().__init__()
        self.app = app
        self.ov = overlay
        self.open_settings = open_settings
        self.check_for_updates = check_for_updates
        self.settings_window = None
        self._icon_day = None

        self.tray = QSystemTrayIcon(self._icon())
        self.menu = QMenu()
        self._build_menu()
        self.menu.aboutToShow.connect(self.sync_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._activated)

        # One click waits a moment, so a double click is not also a click.
        self._click = QTimer(self)
        self._click.setSingleShot(True)
        self._click.setInterval(max(180, app.styleHints().mouseDoubleClickInterval()))
        self._click.timeout.connect(self.toggle_calendar)

        # The icon shows today's date: change it after midnight.
        self._day_timer = QTimer(self)
        self._day_timer.timeout.connect(self._refresh_icon)
        self._day_timer.start(60 * 1000)

        # Reminders before timed events, and the "Next" line in the tooltip.
        self._reminded = set()
        self._remind_timer = QTimer(self)
        self._remind_timer.timeout.connect(self._check_reminders)
        self._remind_timer.start(30 * 1000)

        overlay.status_callback = lambda text: self._tooltip(text)
        overlay.edit_mode_callback = lambda on: (self.sync_menu(), self._tooltip())
        overlay.layout_callback = lambda mode: self.sync_menu()
        overlay.settings_callback = lambda: (self.sync_menu(), self._notify_settings())
        self._tooltip()
        self.sync_menu()
        self._on_message = None
        self.tray.messageClicked.connect(self._message_clicked)
        self.tray.show()

    # ---------- icon and tooltip ----------
    def _icon(self):
        self._icon_day = datetime.date.today()
        return tray_icon(self.ov.cfg.get("accent", DEFAULT_ACCENT), self._icon_day.day)

    def _refresh_icon(self, force=False):
        if force or self._icon_day != datetime.date.today():
            self.tray.setIcon(self._icon())

    def _tooltip(self, status=None):
        status = status if status is not None else (self.ov.sync_status or "")
        lines = [__app_name__]
        if status:
            lines.append(status)
        if self.ov.edit_mode:
            lines.append("Edit mode on")
        nxt = self._next_up()
        if nxt is not None:
            lines.append("Next: {} {}".format(nxt[1].get("time", ""),
                                              (nxt[1].get("title") or "")[:48]))
        self.tray.setToolTip("\n".join(lines))

    def _next_up(self):
        try:
            self.ov._tasks = None
            return self.ov.next_up()
        except Exception:
            return None

    def _check_reminders(self):
        """Gentle tray notices: an early heads-up, a reminder just before,
        and one evening note about tomorrow. Several due at once become one
        notice, so the corner of the screen never fills up."""
        self._tooltip()
        try:
            self.ov._tasks = None
            events = self.ov.timed_on(datetime.date.today())
        except Exception:
            return
        cfg = self.ov.cfg
        remind = max(0, int(cfg.get("remind_minutes", 5) or 0))
        headsup = max(0, int(cfg.get("headsup_minutes", 30) or 0))
        now = datetime.datetime.now()
        soon, early = [], []
        for start, _end, t in events:
            left = (start - now).total_seconds()
            key = (start.isoformat(), t.get("title", ""))
            if remind and -60 <= left <= remind * 60:
                if ("r",) + key not in self._reminded:
                    self._reminded.add(("r",) + key)
                    self._reminded.add(("h",) + key)
                    soon.append((left, t))
            elif headsup > remind and remind * 60 + 60 < left <= headsup * 60:
                if ("h",) + key not in self._reminded:
                    early.append((left, t, ("h",) + key))
        if soon:
            # The heads-ups wait for the next check, 30 seconds later.
            self._remind(soon, urgent=True)
        elif early:
            for item in early:
                self._reminded.add(item[2])
            self._remind([e[:2] for e in early], urgent=False)
        self._check_evening(now)

    def _remind(self, items, urgent):
        from ui.overlay import open_link, time_label
        cfg = self.ov.cfg
        left, t = items[0]
        mins = max(0, int(round(left / 60)))
        at = time_label(t.get("time"), cfg)
        title = t.get("title") or "Coming up"
        if urgent:
            when = "Starting now" if mins == 0 else "In {} min, at {}".format(mins, at)
        else:
            when = "At {} (in {} min)".format(at, mins)
        if len(items) > 1:
            more = len(items) - 1
            when += ". Also {} more {}".format(more, "thing" if more == 1 else "things")
        link = t.get("link")
        if urgent and link:
            self.notify(title, when + ". Click to join.", lambda: open_link(link))
        else:
            self.notify(title, when + ".")

    def _check_evening(self, now):
        """Once each evening, a short note about tomorrow, if it has plans."""
        cfg = self.ov.cfg
        if not cfg.get("evening_nudge", True):
            return
        try:
            if not self.ov._evening(now):
                return
            first, count = self.ov.tomorrow_first(now)
        except Exception:
            return
        today_s = now.date().isoformat()
        if (not count or cfg.get("last_evening_nudge") == today_s
                or getattr(self, "_evening_done", "") == today_s):
            return
        self._evening_done = today_s
        cfg["last_evening_nudge"] = today_s
        try:
            save_config(cfg)
        except Exception:
            pass
        from ui.overlay import time_label
        if first is not None:
            t = first[2]
            text = "First up: {} at {}".format(
                (t.get("title") or "event")[:60], time_label(t.get("time"), cfg))
            if count > 1:
                text += ", and {} more.".format(count - 1)
            else:
                text += "."
        else:
            text = "{} all-day {} planned.".format(
                count, "item" if count == 1 else "items")
        self.notify("Tomorrow", text)

    def notify(self, title, text, on_click=None):
        """A small tray notice instead of a box in the middle of the screen."""
        self._on_message = on_click
        if self.tray.supportsMessages() and self.tray.isVisible():
            self.tray.showMessage(title, text, self._icon(), 8000)

    def _message_clicked(self):
        action, self._on_message = self._on_message, None
        if action is not None:
            action()

    # ---------- menu ----------
    def _action(self, menu, text, slot=None, checkable=False):
        act = QAction(text, menu)
        act.setCheckable(checkable)
        if slot is not None:
            # triggered sends a "checked" flag; the slot ignores it on purpose.
            act.triggered.connect(lambda _checked=False, f=slot: f())
        menu.addAction(act)
        return act

    def _radio(self, parent, title, options, on_pick):
        sub = QMenu(title, parent)
        group = QActionGroup(sub)
        group.setExclusive(True)
        acts = {}
        for value, label in options:
            act = QAction(label, sub)
            act.setCheckable(True)
            act.setData(value)
            group.addAction(act)
            sub.addAction(act)
            act.triggered.connect(lambda _checked=False, v=value: on_pick(v))
            acts[value] = act
        parent.addMenu(sub)
        return sub, acts

    def _build_menu(self):
        m = self.menu
        m.setStyleSheet(settings_qss(self.ov.cfg.get("accent", DEFAULT_ACCENT),
                                     dark=bool(self.ov.cfg.get("dark_mode"))))
        head = QAction(__app_name__, m)
        head.setEnabled(False)
        f = head.font()
        f.setBold(True)
        head.setFont(f)
        m.addAction(head)
        self.act_show = self._action(m, "Show calendar", self.toggle_calendar)
        self.act_settings = self._action(m, "Settings…", self.open_settings)
        m.setDefaultAction(self.act_settings)
        m.addSeparator()
        self.act_edit = self._action(m, "Edit mode", self.toggle_edit, checkable=True)
        self.act_sync = self._action(m, "Sync now", self.sync_now)
        m.addSeparator()

        _, self.layout_acts = self._radio(m, "Layout", LAYOUTS,
                                          lambda v: self.set_layout(v))
        _, self.view_acts = self._radio(m, "View", VIEWS,
                                        lambda v: self.set_view(v))
        _, self.strength_acts = self._radio(m, "Glass panel", STRENGTHS,
                                            lambda v: self.set_strength(v))
        _, self.opacity_acts = self._radio(
            m, "Calendar opacity", OPACITIES,
            lambda v: self.change(calendar_opacity=v))
        fonts = [(f, "System default" if f == "System" else f)
                 for f in self.ov.cfg.get("fonts", ["Limelight", "System"])]
        self.font_menu, self.font_acts = self._radio(
            m, "Font", fonts, lambda v: self.change(font_family=v))
        clock = QMenu("Clock", m)
        self.act_clock = self._action(
            clock, "Show clock",
            lambda: self.change(show_clock=not self.ov.cfg.get("show_clock", True)),
            checkable=True)
        self.act_24h = self._action(
            clock, "24-hour time",
            lambda: self.change(clock_24h=not self.ov.cfg.get("clock_24h", True)),
            checkable=True)
        m.addMenu(clock)
        self.act_weather = self._action(
            m, "Show weather",
            lambda: self.change(show_weather=not self.ov.cfg.get("show_weather", True)),
            checkable=True)
        self.act_match = self._action(
            m, "Match colours to wallpaper",
            lambda: self.change(auto_accent=not self.ov.cfg.get("auto_accent", True),
                                auto_text=not self.ov.cfg.get("auto_accent", True)),
            checkable=True)
        m.addSeparator()
        self.act_desktop = self._action(m, "Stay behind other apps",
                                        self.toggle_desktop_only, checkable=True)
        self.act_screen = self._action(m, "Move to next screen", self.next_screen)
        label = "Open at sign-in" if sys.platform != "win32" else "Start with Windows"
        self.act_startup = self._action(m, label, self.toggle_startup, checkable=True)
        m.addSeparator()
        self._action(m, "Check for updates", lambda: self.check_for_updates(True))
        self._action(m, "Quit", self.app.quit)

    def sync_menu(self):
        """Tick what is really in use right now."""
        cfg = self.ov.cfg
        visible = self.ov.isVisible()
        self.act_show.setText("Hide calendar" if visible and cfg.get("layout") == "tray"
                              else "Show calendar")
        self.act_edit.setChecked(bool(self.ov.edit_mode))
        for value, act in self.layout_acts.items():
            act.setChecked(value == cfg.get("layout", "corner"))
        for value, act in self.view_acts.items():
            act.setChecked(value == cfg.get("view", "month"))
        strength = float(cfg.get("opacity", 0.0) or 0.0) if cfg.get("gradient_enabled", True) else 0.0
        nearest = min(self.strength_acts, key=lambda v: abs(v - strength))
        for value, act in self.strength_acts.items():
            act.setChecked(value == nearest)
        try:
            see = float(cfg.get("calendar_opacity", 1.0))
        except (TypeError, ValueError):
            see = 1.0
        near = min(self.opacity_acts, key=lambda v: abs(v - see))
        for value, act in self.opacity_acts.items():
            act.setChecked(value == near)
        font = cfg.get("font_family", "Limelight")
        if font not in self.font_acts:
            act = QAction(font, self.font_menu)
            act.setCheckable(True)
            act.triggered.connect(lambda _c=False, v=font: self.change(font_family=v))
            next(iter(self.font_acts.values())).actionGroup().addAction(act)
            self.font_menu.addAction(act)
            self.font_acts[font] = act
        for value, act in self.font_acts.items():
            act.setChecked(value == font)
        self.act_clock.setChecked(bool(cfg.get("show_clock", True)))
        self.act_weather.setChecked(bool(cfg.get("show_weather", True)))
        self.act_24h.setChecked(bool(cfg.get("clock_24h", True)))
        self.act_match.setChecked(bool(cfg.get("auto_accent", True)))
        self.act_desktop.setChecked(bool(cfg.get("desktop_only", True)))
        self.act_screen.setEnabled(len(QApplication.screens()) > 1)
        self.act_startup.setEnabled(startup.is_available())
        self.act_startup.setChecked(startup.is_enabled() if startup.is_available()
                                    else bool(cfg.get("start_with_windows")))

    # ---------- one place for every change ----------
    def change(self, relayout=False, **values):
        cfg = self.ov.cfg
        cfg.update(values)
        try:
            save_config(cfg)
        except Exception as exc:
            print("could not save settings:", exc)
        if relayout:
            self.ov.apply_settings(cfg)
        else:
            self.ov.refresh_look()
        self._refresh_icon(force="accent" in values)
        self.sync_menu()
        self._notify_settings()

    def _notify_settings(self):
        win = self.settings_window
        if win is None:
            return
        try:
            if win.isVisible():
                win.refresh_from(self.ov.cfg)
        except RuntimeError:
            # The window was closed and deleted.
            self.settings_window = None

    def settings_applied(self, cfg):
        """Settings pressed Save or Apply."""
        self.ov.apply_settings(cfg)
        self.menu.setStyleSheet(settings_qss(cfg.get("accent", DEFAULT_ACCENT),
                                             dark=bool(cfg.get("dark_mode"))))
        self._refresh_icon(force=True)
        self.sync_menu()

    # ---------- actions ----------
    def set_layout(self, mode):
        if mode == self.ov.cfg.get("layout"):
            return
        self.ov.layout_mode = mode
        self.change(relayout=True, layout=mode)

    def set_view(self, view):
        if view == self.ov.cfg.get("view"):
            return
        self.change(relayout=True, view=view)

    def set_strength(self, value):
        if value <= 0.0:
            self.change(gradient_enabled=False)
        else:
            self.change(gradient_enabled=True, opacity=value)

    def toggle_edit(self):
        self.ov.set_edit_mode(not self.ov.edit_mode)
        self.sync_menu()
        self._tooltip()

    def toggle_desktop_only(self):
        on = not self.ov.cfg.get("desktop_only", True)
        self.change(desktop_only=on)
        if not on:
            self.ov.raise_()

    def toggle_startup(self):
        want = not startup.is_enabled()
        ok = startup.set_enabled(want)
        self.change(start_with_windows=bool(want) if ok else startup.is_enabled())

    def next_screen(self):
        self.ov.next_screen()
        self.ov.apply_settings(self.ov.cfg)
        self._notify_settings()

    def sync_now(self):
        self.ov._sync_all()
        self._tooltip("Syncing…")

    def toggle_calendar(self):
        ov = self.ov
        if ov.cfg.get("layout") == "tray":
            # Clicking the tray icon takes focus from the pop-up, which then
            # closes itself; do not open it again straight away.
            import time
            if ov.isVisible():
                ov.hide()
            elif time.time() - getattr(ov, "popup_hidden_at", 0.0) > 0.8:
                ov.open_from_tray()
        else:
            ov.open_from_tray()
        self.sync_menu()

    def _activated(self, reason):
        R = QSystemTrayIcon.ActivationReason
        if reason == R.Trigger:
            if sys.platform == "darwin":
                # macOS opens the menu on click; nothing else to do.
                return
            self._click.start()
        elif reason == R.DoubleClick:
            self._click.stop()
            self.open_settings()
        elif reason == R.MiddleClick:
            self.toggle_edit()
        elif reason == R.Context:
            self.sync_menu()
