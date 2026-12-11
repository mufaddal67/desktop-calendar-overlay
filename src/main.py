import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt, QRect
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor, QFont

QApplication.setHighDpiScaleFactorRoundingPolicy(
    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

from ui.overlay import Overlay
from ui.settings import SettingsWindow
from ui.theme import settings_qss
from config import load as load_config, save as save_config


def _tray_icon(accent="#7aa2f7"):
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(accent))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(8, 12, 48, 44, 8, 8)
    p.setBrush(QColor(255, 255, 255))
    p.drawRoundedRect(8, 12, 48, 12, 8, 8)
    p.setPen(QColor("#1a1b26"))
    f = QFont("Segoe UI", 22, QFont.Weight.Bold)
    p.setFont(f)
    p.drawText(QRect(8, 24, 48, 32), Qt.AlignmentFlag.AlignCenter,
               str(__import__("datetime").date.today().day))
    p.end()
    return QIcon(pm)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    cfg = load_config()
    ov = Overlay(desktop_mode=True)

    tray = QSystemTrayIcon(_tray_icon(cfg.get("accent", "#7aa2f7")))
    tray.setToolTip("Desktop Calendar")
    ov.status_callback = tray.setToolTip
    menu = QMenu()
    menu.setStyleSheet(settings_qss(cfg.get("accent", "#7aa2f7")))
    act_settings = QAction("Settings...")
    menu.addAction(act_settings)
    menu.addSeparator()
    act_edit = QAction("Toggle edit mode")
    act_sync = QAction("Sync calendars")
    act_show = QAction("Show / Hide")
    act_layout = QMenu("Layout", menu)
    for m in ("corner", "fullwall", "tray"):
        a = QAction(m, act_layout)
        a.triggered.connect(lambda checked=False, mode=m: ov.set_layout(mode))
        act_layout.addAction(a)
    act_font = QMenu("Font", menu)
    for f in cfg.get("fonts", ["Segoe UI"]):
        a = QAction(f, act_font)
        a.triggered.connect(lambda checked=False, font=f: _set_font(ov, font))
        act_font.addAction(a)
    act_color = QMenu("Overlay colour", menu)
    a_start = QAction("Gradient start…")
    a_start.triggered.connect(lambda: ov.pick_color("gradient_start", "Gradient start"))
    a_end = QAction("Gradient end…")
    a_end.triggered.connect(lambda: ov.pick_color("gradient_end", "Gradient end"))
    a_accent = QAction("Accent…")
    a_accent.triggered.connect(lambda: ov.pick_color("accent", "Accent colour"))
    a_drop1 = QAction("Pick gradient start from screen")
    a_drop1.triggered.connect(lambda: ov.pick_from_screen("gradient_start", "Pick gradient start"))
    a_drop2 = QAction("Pick gradient end from screen")
    a_drop2.triggered.connect(lambda: ov.pick_from_screen("gradient_end", "Pick gradient end"))
    a_drop3 = QAction("Pick accent from screen")
    a_drop3.triggered.connect(lambda: ov.pick_from_screen("accent", "Pick accent"))
    for a in (a_start, a_end, a_accent):
        act_color.addAction(a)
    act_color.addSeparator()
    for a in (a_drop1, a_drop2, a_drop3):
        act_color.addAction(a)
    act_clock = QAction("12-hour clock")
    act_clock.setCheckable(True)
    act_clock.setChecked(not cfg.get("clock_24h", True))
    act_clock.triggered.connect(lambda checked: _set_clock(ov, not checked))
    act_grad = QAction("Show gradient background")
    act_grad.setCheckable(True)
    act_grad.setChecked(cfg.get("gradient_enabled", True))
    act_grad.triggered.connect(lambda checked: _set_gradient(ov, checked))
    act_screen = QAction("Move to next screen")
    act_screen.triggered.connect(ov.next_screen)
    act_desktop = QAction("Stay on the desktop (behind apps)")
    act_desktop.setCheckable(True)
    act_desktop.setChecked(cfg.get("desktop_only", True))
    act_desktop.triggered.connect(lambda checked: _set_desktop_only(ov, checked))
    act_quit = QAction("Quit")
    action_settings = None

    def open_settings():
        nonlocal action_settings
        win = SettingsWindow(load_config(), on_apply=ov.apply_settings,
                             on_sync=ov._sync_all)
        action_settings = win
        win.show()
        win.raise_()
        win.activateWindow()

    act_settings.triggered.connect(open_settings)
    act_edit.triggered.connect(lambda: ov.set_edit_mode(not ov.edit_mode))
    act_sync.triggered.connect(ov._sync_all)
    menu.addAction(act_edit)
    menu.addAction(act_sync)
    menu.addAction(act_show)
    menu.addMenu(act_layout)
    menu.addMenu(act_font)
    menu.addMenu(act_color)
    menu.addAction(act_clock)
    menu.addAction(act_grad)
    menu.addAction(act_screen)
    menu.addAction(act_desktop)
    menu.addSeparator()
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    def on_tray(reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            ov.open_from_tray()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            open_settings()

    tray.activated.connect(on_tray)
    tray.show()

    act_show.triggered.connect(lambda: (ov.hide() if ov.isVisible() else (ov.show(), ov.raise_())))
    act_quit.triggered.connect(app.quit)

    if cfg.get("layout") == "tray":
        ov.hide()

    sys.exit(app.exec())


def _set_font(ov, font):
    cfg = load_config()
    cfg["font_family"] = font
    save_config(cfg)
    ov.cfg = cfg
    ov.update()


def _set_clock(ov, use_24h):
    ov.cfg["clock_24h"] = use_24h
    save_config(ov.cfg)
    ov.update()


def _set_desktop_only(ov, on):
    ov.cfg["desktop_only"] = on
    save_config(ov.cfg)
    ov.update()


def _set_gradient(ov, on):
    ov.cfg["gradient_enabled"] = on
    save_config(ov.cfg)
    ov.update()


if __name__ == "__main__":
    main()
