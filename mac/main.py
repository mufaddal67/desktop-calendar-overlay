import sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui import QAction

QApplication.setHighDpiScaleFactorRoundingPolicy(
    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

from overlay_mac import Overlay

def main():
    app = QApplication(sys.argv)
    app.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps, True)
    app.setQuitOnLastWindowClosed(False)
    ov = Overlay(desktop_mode=True)

    tray = QSystemTrayIcon()
    tray.setToolTip("Desktop Calendar")
    menu = QMenu()
    act_edit = QAction("Toggle edit mode")
    act_sync = QAction("Sync Google Calendar")
    act_hide = QAction("Hide / Show")
    act_quit = QAction("Quit")
    menu.addAction(act_edit)
    menu.addAction(act_sync)
    menu.addAction(act_hide)
    menu.addSeparator()
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.show()

    act_edit.triggered.connect(lambda: ov.set_edit_mode(not ov.edit_mode))
    act_sync.triggered.connect(ov._sync_all)
    act_hide.triggered.connect(lambda: ov.hide() if ov.isVisible() else ov.show())
    act_quit.triggered.connect(app.quit)

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
