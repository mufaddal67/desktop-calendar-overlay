import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui import QAction

QApplication.setHighDpiScaleFactorRoundingPolicy(
    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

from ui.overlay import Overlay
from config import load as load_config, save as save_config

def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    cfg = load_config()
    ov = Overlay(desktop_mode=True)

    tray = QSystemTrayIcon()
    tray.setToolTip("Desktop Calendar")
    menu = QMenu()
    act_edit = QAction("Toggle edit mode")
    act_sync = QAction("Sync calendars")
    act_show = QAction("Show / Hide")
    act_layout = QMenu("Layout", menu)
    for m in ("corner", "fullwall", "tray"):
        a = QAction(m, act_layout)
        a.triggered.connect(lambda checked=False, mode=m: (setattr(ov, "layout_mode", mode), ov.set_layout(mode)))
        act_layout.addAction(a)
    act_font = QMenu("Font", menu)
    for f in cfg.get("fonts", ["Segoe UI"]):
        a = QAction(f, act_font)
        a.triggered.connect(lambda checked=False, font=f: _set_font(ov, font))
        act_font.addAction(a)
    act_quit = QAction("Quit")
    menu.addAction(act_edit)
    menu.addAction(act_sync)
    menu.addAction(act_show)
    menu.addMenu(act_layout)
    menu.addMenu(act_font)
    menu.addSeparator()
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: ov.open_from_tray() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
    tray.show()

    def toggle_edit():
        ov.set_edit_mode(not ov.edit_mode)

    def sync():
        ov._sync_all()

    def toggle_show():
        if ov.isVisible():
            ov.hide()
        else:
            ov.show()
            ov.raise_()

    act_edit.triggered.connect(toggle_edit)
    act_sync.triggered.connect(sync)
    act_show.triggered.connect(toggle_show)
    act_quit.triggered.connect(app.quit)

    # if tray layout, start hidden
    if cfg.get("layout") == "tray":
        ov.hide()

    sys.exit(app.exec())


def _set_font(ov, font):
    from config import load as load_config, save as save_config
    cfg = load_config()
    cfg["font_family"] = font
    save_config(cfg)
    ov.cfg = cfg
    ov.update()

if __name__ == "__main__":
    main()
