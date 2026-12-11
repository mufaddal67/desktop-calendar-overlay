"""Shared look for every window: colours, fonts and the stylesheet."""
import sys

DEFAULT_ACCENT = "#7aa2f7"

_QSS = """
QWidget {
    color: #dfe4f0;
    font-family: "Segoe UI", "Inter", "Helvetica Neue", sans-serif;
    font-size: 13px;
}
QDialog, QMessageBox { background: #10131b; }
QLabel#AppTitle { font-size: 23px; font-weight: 600; color: #ffffff; }
QLabel#AppSubtitle { color: #8b94a8; font-size: 12px; }
QLabel#Hint { color: #8b94a8; font-size: 11px; }
QLabel#DayTitle { font-size: 19px; font-weight: 600; color: #ffffff; }
QLabel#DaySubtitle { color: #8b94a8; font-size: 11px; }

QTabWidget::pane { border: none; background: transparent; }
QTabBar::tab {
    background: transparent; color: #8b94a8;
    padding: 7px 15px; margin-right: 5px; border-radius: 8px;
}
QTabBar::tab:hover { color: #dfe4f0; background: #1a1f2b; }
QTabBar::tab:selected { background: #232c3d; color: #ffffff; }

QGroupBox {
    background: #161a24; border: 1px solid #232a38;
    border-radius: 12px; margin-top: 18px;
    padding: 14px 16px 12px 16px;
    font-weight: 600; color: #a9b2c8;
}
QGroupBox::title {
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 12px; top: 2px; padding: 0 4px;
}

QPushButton {
    background: #212836; border: 1px solid #2e3747;
    border-radius: 8px; padding: 6px 14px; color: #dfe4f0;
}
QPushButton:hover { background: #2a3243; border-color: #3c4759; }
QPushButton:pressed { background: #1b2230; }
QPushButton:disabled { color: #5b6478; border-color: #232a38; }
QPushButton#Primary {
    background: @accent; color: @ink; border: none; font-weight: 600;
    padding: 7px 20px;
}
QPushButton#Primary:hover { background: @accent; }
QPushButton#Primary:pressed { background: @accent; }
QPushButton#Danger { color: #f7768e; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
    background: #0e1119; border: 1px solid #2a3141; border-radius: 8px;
    padding: 5px 9px; color: #dfe4f0;
    selection-background-color: @accent; selection-color: @ink;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QDateEdit:focus { border-color: @accent; }
QLineEdit::placeholder { color: #5b6478; }
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView {
    background: #151a24; border: 1px solid #2a3141;
    selection-background-color: #262f42; selection-color: #ffffff;
    outline: none;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QDateEdit::up-button, QDateEdit::down-button {
    width: 15px; border: none; background: transparent;
}

QCheckBox { spacing: 9px; }
QCheckBox::indicator {
    width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid #39435a; background: #0e1119;
}
QCheckBox::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked { background: @accent; border-color: @accent; }

QSlider::groove:horizontal { height: 4px; background: #242a38; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #ffffff; width: 14px; margin: -6px 0; border-radius: 7px;
}

QListWidget {
    background: #0e1119; border: 1px solid #2a3141;
    border-radius: 10px; padding: 6px; outline: none;
}
QListWidget::item { padding: 7px 6px; border-radius: 7px; }
QListWidget::item:hover { background: #171d29; }
QListWidget::item:selected { background: #232c3d; color: #ffffff; }

QMenu {
    background: #151a24; border: 1px solid #262d3c;
    border-radius: 10px; padding: 6px;
}
QMenu::item { padding: 6px 24px 6px 12px; border-radius: 6px; }
QMenu::item:selected { background: #232c3d; }
QMenu::separator { height: 1px; background: #262d3c; margin: 6px 8px; }

QToolTip {
    background: #1b2130; color: #dfe4f0;
    border: 1px solid #2f3849; border-radius: 6px; padding: 4px 8px;
}
QScrollBar:vertical {
    background: transparent; width: 10px; margin: 2px;
}
QScrollBar::handle:vertical { background: #2e3747; border-radius: 5px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #3c4759; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

QCalendarWidget QWidget { alternate-background-color: #171b25; }
QCalendarWidget QAbstractItemView {
    background: #12161f; selection-background-color: @accent;
    selection-color: @ink; outline: none;
}
QCalendarWidget QToolButton { color: #dfe4f0; background: transparent; }
QCalendarWidget QToolButton:hover { background: #232c3d; border-radius: 6px; }
"""


def _ink(accent):
    """Dark text for a bright accent, white for a dark one."""
    from PyQt6.QtGui import QColor
    c = QColor(accent)
    if not c.isValid():
        return "#10131b"
    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return "#10131b" if lum > 140 else "#ffffff"


def settings_qss(accent=DEFAULT_ACCENT):
    """Dark, modern stylesheet used by the settings window and the menus."""
    return (_QSS.replace("@accent", accent or DEFAULT_ACCENT)
                 .replace("@ink", _ink(accent or DEFAULT_ACCENT)))


def apply_dark_title_bar(widget):
    """Give the native Windows title bar the dark look (no-op elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(widget.winId())
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
