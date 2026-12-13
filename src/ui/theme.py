"""Shared look for every app window: clean neutral surfaces, one accent.

Light and dark palettes share one stylesheet template. settings_qss() fills
it in; every window and the tray menu use it, so they all match.
"""
import sys

LIGHT = {
    "bg": "#f5f6f8",
    "surface": "#ffffff",
    "surface2": "#eef0f3",
    "surface3": "#e3e6eb",
    "ink": "#111318",
    "ink2": "#2a2e36",
    "muted": "#646b78",
    "muted2": "#9399a5",
    "line": "rgba(17, 19, 24, 0.10)",
    "lineSoft": "rgba(17, 19, 24, 0.06)",
    "lineStrong": "rgba(17, 19, 24, 0.22)",
    "field": "#ffffff",
}

DARK = {
    "bg": "#121317",
    "surface": "#1a1c21",
    "surface2": "#23262d",
    "surface3": "#2d3139",
    "ink": "#f3f4f6",
    "ink2": "#d8dbe1",
    "muted": "#9aa2ae",
    "muted2": "#6c7380",
    "line": "rgba(255, 255, 255, 0.09)",
    "lineSoft": "rgba(255, 255, 255, 0.05)",
    "lineStrong": "rgba(255, 255, 255, 0.22)",
    "field": "#15171b",
}

ACCENT = "#5b8cff"
DEFAULT_ACCENT = ACCENT
DEFAULT_TEXT = "#14161b"

# Older names, kept so existing imports still work.
PAPER = LIGHT["bg"]
CARD = LIGHT["surface"]
INK = LIGHT["ink"]
MUTED = LIGHT["muted"]
SAGE = "#3ecf8e"

SANS = ('"Segoe UI Variable Text", "Segoe UI", "SF Pro Text", '
        '"Helvetica Neue", "Inter", sans-serif')
DISPLAY = ('"Segoe UI Variable Display", "Segoe UI", "SF Pro Display", '
           '"Helvetica Neue", "Inter", sans-serif')
# Titles use Limelight, like the website (bundled in assets/fonts).
TITLE = '"Limelight", ' + DISPLAY
MONO = '"Cascadia Mono", "SF Mono", "JetBrains Mono", Consolas, monospace'

_QSS = """
QWidget {
    color: @ink2;
    font-family: @sans;
    font-size: 13px;
}
QDialog, QMessageBox, QProgressDialog, QInputDialog { background: @bg; }

QLabel#AppTitle { font-family: @title; font-size: 15px; font-weight: 400; color: @ink; letter-spacing: 0.6px; }
QLabel#BrandTitle { font-family: @title; font-size: 13px; color: @ink; letter-spacing: 0.3px; }
QLabel#AppSubtitle { color: @muted; font-size: 12px; }
QLabel#PageTitle { font-family: @title; font-size: 20px; font-weight: 400; color: @ink; letter-spacing: 0.8px; }
QLabel#Hint { color: @muted; font-size: 12px; }
QLabel#TabIntro { color: @muted; font-size: 12px; }
QLabel#FieldHint { color: @muted; font-size: 11px; }
QLabel#DayTitle { font-family: @title; font-size: 18px; font-weight: 400; color: @ink; letter-spacing: 0.6px; }
QLabel#DaySubtitle { color: @muted; font-size: 12px; }
QLabel#SectionTitle {
    color: @muted; font-size: 11px; font-weight: 600; letter-spacing: 0.8px;
}
QLabel#PreviewCaption { color: @muted; font-size: 11px; }

/* ---------- sidebar ---------- */
QFrame#Sidebar { background: @surface; border-right: 1px solid @line; }
QListWidget#NavSidebar {
    background: transparent; border: none; padding: 0; outline: none;
}
QListWidget#NavSidebar::item {
    color: @muted; font-size: 13px;
    padding: 9px 10px; margin: 1px 0;
    border: none; border-radius: 8px;
}
QListWidget#NavSidebar::item:hover { background: @surface2; color: @ink; }
QListWidget#NavSidebar::item:selected {
    background: @accentSoft; color: @ink; font-weight: 600;
}
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }

/* ---------- cards ---------- */
QFrame#Card {
    background: @surface; border: 1px solid @line; border-radius: 12px;
}
QFrame#PreviewPanel {
    background: @surface; border-left: 1px solid @line;
}
QFrame#Footer { background: @surface; border-top: 1px solid @line; }
QGroupBox {
    background: @surface;
    border: 1px solid @line;
    border-radius: 12px;
    margin-top: 26px;
    padding: 16px 16px 14px 16px;
    font-size: 13px; font-weight: 600; color: @ink;
}
QGroupBox::title {
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 4px; top: 4px; padding: 0 2px;
    background: transparent;
}

/* ---------- buttons ---------- */
QPushButton {
    background: @surface; border: 1px solid @line; border-radius: 8px;
    padding: 7px 14px; color: @ink2; font-weight: 500;
}
QPushButton:hover { background: @surface2; border-color: @lineStrong; }
QPushButton:pressed { background: @surface3; }
QPushButton:disabled { color: @muted2; border-color: @lineSoft; background: transparent; }
QPushButton#Primary {
    background: @accent; color: @onAccent; border: 1px solid @accent;
    font-weight: 600; padding: 7px 18px;
}
QPushButton#Primary:hover { background: @accentHover; border-color: @accentHover; }
QPushButton#Primary:pressed { background: @accentHover; }
QPushButton#Danger { color: #e5484d; }
QPushButton#Danger:hover { background: rgba(229, 72, 77, 0.10); border-color: rgba(229, 72, 77, 0.4); }
QPushButton#Ghost { background: transparent; border: none; color: @muted; }
QPushButton#Ghost:hover { color: @ink; background: @surface2; }

/* ---------- inputs ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit {
    background: @field; border: 1px solid @line; border-radius: 8px;
    padding: 6px 10px; color: @ink2; min-height: 18px;
    selection-background-color: @accent; selection-color: @onAccent;
}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover,
QDoubleSpinBox:hover, QDateEdit:hover, QTimeEdit:hover { border-color: @lineStrong; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QDateEdit:focus, QTimeEdit:focus { border: 1px solid @accent; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled,
QDoubleSpinBox:disabled, QTimeEdit:disabled { color: @muted2; background: @surface2; }
QComboBox::drop-down, QDateEdit::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: @surface; border: 1px solid @line; border-radius: 8px;
    selection-background-color: @accentSoft; selection-color: @ink;
    outline: none; padding: 4px;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QDateEdit::up-button, QDateEdit::down-button,
QTimeEdit::up-button, QTimeEdit::down-button {
    width: 16px; border: none; background: transparent;
}

QCheckBox { spacing: 10px; color: @ink2; }
QCheckBox::indicator {
    width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid @lineStrong; background: @field;
}
QCheckBox::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked { background: @accent; border-color: @accent; }
QCheckBox:disabled { color: @muted2; }

QSlider::groove:horizontal { height: 4px; background: @surface3; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #ffffff; border: 1px solid @lineStrong;
    width: 16px; height: 16px; margin: -7px 0; border-radius: 8px;
}
QSlider::handle:horizontal:hover { border-color: @accent; }

QListWidget {
    background: @field; border: 1px solid @line;
    border-radius: 10px; padding: 4px; outline: none;
}
QListWidget::item { padding: 8px 8px; border-radius: 6px; }
QListWidget::item:hover { background: @surface2; }
QListWidget::item:selected { background: @accentSoft; color: @ink; }

QMenu {
    background: @surface; border: 1px solid @line;
    border-radius: 10px; padding: 5px;
}
QMenu::item { padding: 7px 28px 7px 12px; border-radius: 6px; color: @ink2; }
QMenu::item:selected { background: @accentSoft; color: @ink; }
QMenu::item:disabled { color: @muted; }
QMenu::separator { height: 1px; background: @line; margin: 5px 6px; }
QMenu::indicator { width: 14px; height: 14px; left: 6px; }

QToolTip {
    background: @ink; color: @bg;
    border: none; border-radius: 6px; padding: 5px 8px;
}
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical {
    background: @lineStrong; border-radius: 4px; min-height: 26px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

QCalendarWidget QWidget { alternate-background-color: @surface2; }
QCalendarWidget QAbstractItemView {
    background: @surface; selection-background-color: @accent;
    selection-color: @onAccent; outline: none;
}
QCalendarWidget QToolButton { color: @ink2; background: transparent; }
QCalendarWidget QToolButton:hover { background: @surface2; border-radius: 6px; }

QFrame#Hairline { background: @line; max-height: 1px; border: none; }

/* ---------- settings: cards, tiles, pills ---------- */
QLabel#CardTitle { color: @ink; font-size: 14px; font-weight: 600; }
QLabel#CardHint { color: @muted; font-size: 12px; }
QLabel#RowLabel { color: @ink2; }
QFrame#Card QLabel { background: transparent; }
QFrame#SidebarFoot { background: transparent; border-top: 1px solid @line; }
QLabel#SideMeta { color: @muted; font-size: 11px; }
QLabel#StatusDot { color: @accent; font-size: 12px; font-weight: 600; }
QFrame#Tile {
    background: @surface; border: 1px solid @line; border-radius: 12px;
}
QFrame#Tile:hover { border-color: @lineStrong; }
QFrame#Tile QLabel { background: transparent; }
QLabel#TileTitle { color: @ink; font-size: 13px; font-weight: 600; }
QLabel#TileText { color: @muted; font-size: 12px; }
QLabel#Pill {
    background: @accentSoft; color: @ink; border-radius: 9px;
    padding: 2px 8px; font-size: 11px; font-weight: 600;
}
QLabel#Empty { color: @muted; font-size: 12px; padding: 18px; }
QPushButton#Small { padding: 5px 11px; font-size: 12px; }
QPushButton#Link {
    background: transparent; border: none; color: @muted;
    padding: 2px 0; font-size: 11px; text-align: left;
}
QPushButton#Link:hover { color: @accent; }
"""


def _glyphs(ink, on_accent):
    """Small SVG icons for ticks and arrows, written once to a temp folder.

    Qt stylesheets only take images by file path, and a styled check box or
    combo box drops its built-in tick and arrow.
    """
    import os
    import tempfile
    folder = os.path.join(tempfile.gettempdir(), "desktop_calendar_ui")
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception:
        return {}
    shapes = {
        "check": ('<path d="M3.5 8.5l3 3 6-7" fill="none" stroke="{c}" '
                  'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'),
        "down": ('<path d="M4 6l4 4 4-4" fill="none" stroke="{c}" '
                 'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'),
        "up": ('<path d="M4 10l4-4 4 4" fill="none" stroke="{c}" '
               'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'),
        "right": ('<path d="M6 4l4 4-4 4" fill="none" stroke="{c}" '
                  'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'),
    }
    colours = {"check": on_accent, "menucheck": ink, "down": ink, "up": ink,
               "right": ink}
    out = {}
    for name, colour in colours.items():
        shape = shapes["check" if name == "menucheck" else name]
        tag = colour.strip("#")
        path = os.path.join(folder, f"{name}_{tag}.svg")
        if not os.path.exists(path):
            try:
                with open(path, "w") as f:
                    f.write('<svg xmlns="http://www.w3.org/2000/svg" width="16" '
                            'height="16" viewBox="0 0 16 16">'
                            + shape.replace("{c}", colour) + "</svg>")
            except Exception:
                continue
        out[name] = path.replace("\\", "/")
    return out


def _glyph_qss(ink, on_accent):
    g = _glyphs(ink, on_accent)
    if not g:
        return ""
    rules = []
    if "check" in g:
        rules.append("QCheckBox::indicator:checked { image: url(%s); }" % g["check"])
    if "menucheck" in g:
        rules.append("QMenu::indicator:checked { image: url(%s); }" % g["menucheck"])
    if "down" in g:
        rules.append("QComboBox::down-arrow, QDateEdit::down-arrow { image: url(%s); "
                     "width: 12px; height: 12px; }" % g["down"])
        rules.append("QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, "
                     "QTimeEdit::down-arrow { image: url(%s); "
                     "width: 10px; height: 10px; }" % g["down"])
    if "up" in g:
        rules.append("QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, "
                     "QTimeEdit::up-arrow { image: url(%s); "
                     "width: 10px; height: 10px; }" % g["up"])
    if "right" in g:
        rules.append("QMenu::right-arrow { image: url(%s); width: 12px; height: 12px; }"
                     % g["right"])
    return "\n".join(rules)


def _rgba(color, alpha):
    from PyQt6.QtGui import QColor
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


def palette(dark=False):
    return DARK if dark else LIGHT


# The colours of the last stylesheet made, for widgets that paint themselves
# (ui.widgets): switches, chips and icons follow light/dark and the accent.
_CURRENT = dict(LIGHT, accent=DEFAULT_ACCENT, dark=False)


def current():
    return _CURRENT


def settings_qss(accent=DEFAULT_ACCENT, dark=False):
    """The stylesheet used by every app window and menu."""
    from PyQt6.QtGui import QColor
    a = QColor_valid(accent) or DEFAULT_ACCENT
    pal = palette(dark)
    hover = QColor(a).lighter(112) if dark else QColor(a).darker(112)
    values = dict(pal)
    values.update({
        "accentHover": hover.name(),
        "accentSoft": _rgba(a, 0.22 if dark else 0.13),
        "accent": a,
        "onAccent": ink_for(a),
        "display": DISPLAY,
        "title": TITLE,
        "sans": SANS,
        "mono": MONO,
    })
    _CURRENT.clear()
    _CURRENT.update(pal)
    _CURRENT.update({"accent": a, "dark": bool(dark)})
    out = _QSS
    # Longest names first, so "@surface2" is not eaten by "@surface".
    for key in sorted(values, key=len, reverse=True):
        out = out.replace("@" + key, values[key])
    return out + _glyph_qss(pal["muted"], ink_for(a))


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
    return "#111318" if lum > 165 else "#ffffff"


def apply_dark_title_bar(widget, dark=False):
    """Windows only: match the title bar to the window (light or dark)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(widget.winId())
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


# Old name, kept so existing imports still work.
apply_light_title_bar = apply_dark_title_bar
