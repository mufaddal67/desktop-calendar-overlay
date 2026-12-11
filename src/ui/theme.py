"""Shared look for every window: the same warm paper and ink as the website."""
import sys

# Palette, copied from the website stylesheet so both match.
PAPER = "#f3efe6"
PAPER_2 = "#ece6d9"
PAPER_3 = "#e3dccb"
CARD = "#faf6ec"
INK = "#17160f"
INK_2 = "#2b2921"
MUTED = "#6d6759"
MUTED_2 = "#8c8575"
LINE = "rgba(23, 22, 15, 0.13)"
LINE_SOFT = "rgba(23, 22, 15, 0.07)"
ACCENT = "#c1442e"
ACCENT_2 = "#a5361f"
SAGE = "#3f5d4b"

DEFAULT_ACCENT = ACCENT
DEFAULT_TEXT = "#1c1a17"

SERIF = '"Georgia", "Iowan Old Style", serif'
SANS = '"Segoe UI", "Inter Tight", sans-serif'
MONO = '"Cascadia Mono", "JetBrains Mono", Consolas, monospace'

_QSS = """
QWidget {
    color: @ink2;
    font-family: @sans;
    font-size: 13px;
}
QDialog, QMessageBox, QProgressDialog { background: @paper; }

QLabel#AppTitle {
    font-family: @serif; font-size: 28px; color: @ink;
}
QLabel#AppSubtitle { color: @muted; font-size: 12px; }
QLabel#Hint { color: @muted2; font-size: 11px; }
QLabel#TabIntro { color: @muted; font-size: 12px; }
QLabel#FieldHint { color: @muted2; font-size: 11px; }
QLabel#DayTitle { font-family: @serif; font-size: 22px; color: @ink; }
QLabel#DaySubtitle { color: @muted; font-size: 11px; }

/* ---------- tabs: pill, dark when selected ---------- */
QTabWidget::pane { border: none; background: transparent; }
QTabWidget::tab-bar { alignment: left; }
QTabBar::tab {
    background: transparent; color: @muted;
    padding: 7px 16px; margin: 0 6px 0 0;
    border: 1px solid transparent; border-radius: 999px;
    font-size: 12px; letter-spacing: 0.2px;
}
QTabBar::tab:hover { color: @ink; background: @paper2; }
QTabBar::tab:selected {
    background: @ink; color: @paper; border-color: @ink;
}

/* ---------- settings sidebar: round bubbles in a column ---------- */
QListWidget#NavSidebar {
    background: transparent; border: none; padding: 0; outline: none;
}
QListWidget#NavSidebar::item {
    color: @muted; font-size: 12px;
    padding: 9px 14px; margin: 3px 0;
    border: 1px solid transparent; border-radius: 999px;
}
QListWidget#NavSidebar::item:hover { background: @paper2; color: @ink; }
QListWidget#NavSidebar::item:selected { background: @ink; color: @paper; }
QPushButton#BackLink {
    background: transparent; border: none; color: @muted;
    text-align: left; padding: 3px 2px; font-size: 12px;
}
QPushButton#BackLink:hover { background: transparent; color: @ink; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }

/* ---------- cards ---------- */
QGroupBox {
    background: @card;
    border: 1px solid @line;
    border-radius: 14px;
    margin-top: 30px;
    padding: 22px 16px 14px 16px;
    font-family: @serif; font-size: 15px; color: @ink;
}
QGroupBox::title {
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 12px; top: 6px; padding: 0 4px;
    background: transparent;
}

/* ---------- buttons ---------- */
QPushButton {
    background: @card; border: 1px solid @line; border-radius: 9px;
    padding: 7px 14px; color: @ink2;
}
QPushButton:hover { background: #ffffff; border-color: rgba(23, 22, 15, 0.28); }
QPushButton:pressed { background: @paper2; }
QPushButton:disabled { color: @muted2; border-color: @lineSoft; background: transparent; }
QPushButton#Primary {
    background: @accent; color: #ffffff; border: 1px solid @accent;
    font-weight: 600; padding: 8px 20px;
}
QPushButton#Primary:hover { background: @accent2; border-color: @accent2; }
QPushButton#Primary:pressed { background: @accent2; }
QPushButton#Danger { color: @accent2; }

/* ---------- inputs ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
    background: #ffffff; border: 1px solid @line; border-radius: 9px;
    padding: 6px 10px; color: @ink2;
    selection-background-color: @accent; selection-color: #ffffff;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QDateEdit:focus { border-color: @accent; }
QLineEdit::placeholder { color: @muted2; }
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView {
    background: #ffffff; border: 1px solid @line;
    selection-background-color: @paper3; selection-color: @ink;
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
    border: 1px solid rgba(23, 22, 15, 0.30); background: #ffffff;
}
QCheckBox::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked { background: @accent; border-color: @accent; }

QSlider::groove:horizontal { height: 4px; background: @paper3; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent; border-radius: 2px; }
QSlider::handle:horizontal {
    background: @ink; width: 14px; margin: -6px 0; border-radius: 7px;
}

QListWidget {
    background: #ffffff; border: 1px solid @line;
    border-radius: 12px; padding: 6px; outline: none;
}
QListWidget::item { padding: 7px 6px; border-radius: 8px; }
QListWidget::item:hover { background: @paper; }
QListWidget::item:selected { background: @paper3; color: @ink; }

QMenu {
    background: @card; border: 1px solid @line;
    border-radius: 12px; padding: 6px;
}
QMenu::item { padding: 7px 26px 7px 14px; border-radius: 7px; }
QMenu::item:selected { background: @ink; color: @paper; }
QMenu::separator { height: 1px; background: @lineSoft; margin: 6px 8px; }

QToolTip {
    background: @ink; color: @paper;
    border: 1px solid @ink; border-radius: 7px; padding: 4px 8px;
}
QScrollBar:vertical {
    background: transparent; width: 10px; margin: 2px;
}
QScrollBar::handle:vertical {
    background: rgba(23, 22, 15, 0.22); border-radius: 5px; min-height: 26px;
}
QScrollBar::handle:vertical:hover { background: rgba(23, 22, 15, 0.38); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

QCalendarWidget QWidget { alternate-background-color: @paper2; }
QCalendarWidget QAbstractItemView {
    background: #ffffff; selection-background-color: @accent;
    selection-color: #ffffff; outline: none;
}
QCalendarWidget QToolButton { color: @ink2; background: transparent; }
QCalendarWidget QToolButton:hover { background: @paper2; border-radius: 7px; }

QFrame#Hairline { background: @lineSoft; max-height: 1px; border: none; }
"""


def settings_qss(accent=DEFAULT_ACCENT):
    """Paper-and-ink stylesheet used by every app window and menu."""
    a = QColor_valid(accent) or DEFAULT_ACCENT
    return (_QSS.replace("@accent2", ACCENT_2)
                 .replace("@accent", a)
                 .replace("@ink2", INK_2)
                 .replace("@ink", INK)
                 .replace("@muted2", MUTED_2)
                 .replace("@muted", MUTED)
                 .replace("@paper3", PAPER_3)
                 .replace("@paper2", PAPER_2)
                 .replace("@paper", PAPER)
                 .replace("@card", CARD)
                 .replace("@lineSoft", LINE_SOFT)
                 .replace("@line", LINE)
                 .replace("@serif", SERIF)
                 .replace("@mono", MONO)
                 .replace("@sans", SANS))


def QColor_valid(value):
    """Return the colour as hex when it is valid, else an empty string."""
    from PyQt6.QtGui import QColor
    c = QColor(value)
    return c.name() if c.isValid() else ""


def ink_for(accent):
    """Dark text for a bright fill, white for a dark one."""
    from PyQt6.QtGui import QColor
    c = QColor(accent)
    if not c.isValid():
        return "#ffffff"
    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return "#17160f" if lum > 150 else "#ffffff"


def apply_dark_title_bar(widget):
    """Windows only: use a light title bar to match the paper window."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(widget.winId())
        value = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


# Old name, kept so existing imports still work.
apply_light_title_bar = apply_dark_title_bar
