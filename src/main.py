import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui import QAction

QApplication.setHighDpiScaleFactorRoundingPolicy(
    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

from ui.overlay import Overlay
from win.desktop_parent import parent_to_desktop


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

    def toggle_edit():
        ov.set_edit_mode(not ov.edit_mode)

    def sync():
        ov._sync_all()

    def toggle_hide():
        if ov.isVisible():
            ov.hide()
        else:
            ov.show()

    act_edit.triggered.connect(toggle_edit)
    act_sync.triggered.connect(sync)
    act_hide.triggered.connect(toggle_hide)
    act_quit.triggered.connect(app.quit)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
