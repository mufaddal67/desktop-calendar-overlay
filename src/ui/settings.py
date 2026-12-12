"""Settings window: every option in one clean place, split into five tabs."""
import os
import sys

from PyQt6.QtCore import Qt, QDate, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QVBoxLayout,
                             QHBoxLayout, QFormLayout, QGroupBox, QLabel,
                             QCheckBox, QComboBox, QLineEdit, QPushButton,
                             QListWidget, QListWidgetItem, QSpinBox,
                             QDoubleSpinBox, QSlider, QStackedWidget, QWidget,
                             QDateEdit, QColorDialog, QMessageBox, QFileDialog,
                             QFrame, QScrollArea, QInputDialog)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import load as load_config, save as save_config, calendar_source
from storage import dedupe_all, tasks_for
from ui.overlay import DayDetailDialog, ScreenEyedropper, Overlay
from integrations.apple_calendar import list_calendars as apple_list_calendars
from ui.startup import (is_available as startup_available,
                        is_enabled as startup_enabled,
                        set_enabled as set_startup)
from ui.theme import (settings_qss, apply_dark_title_bar, DEFAULT_ACCENT,
                      ACCENT, ink_for)

CAL_TYPES = [("Google Calendar", "google"),
             ("iCal / Outlook / Apple iCloud (.ics URL or file)", "ics")]


def _text_color(bg):
    return ink_for(bg)


def _caps(text):
    """Put a capital on every word, for the labels in this window.

    Words with digits or symbols are left alone, so things like "24-hour time
    (9:05 PM)", "#c1442e" and ".ics" keep their look.
    """
    keep = {".ics", ".exe", ".zip", "iCal", "URL", "Google", "Windows",
            "macOS", "HH:MM", "#c1442e"}
    out = []
    for word in str(text).split(" "):
        if not word:
            out.append(word)
            continue
        bare = word.strip(",:;!?()[]").rstrip(".")
        if bare in keep or bare.lower() in ("ics", "ical") or word.startswith("#"):
            out.append(word)
            continue
        letters = [i for i, ch in enumerate(word) if ch.isalpha()]
        if not letters:
            out.append(word)
            continue
        i = letters[0]
        word = word[:i] + word[i].upper() + word[i + 1:]
        out.append(word)
    return " ".join(out)


class ColorSwatch(QPushButton):
    """Colour button. Click opens the spectrum, right-click uses the dropper."""

    changed = pyqtSignal(str)

    def __init__(self, color="#ffffff", parent=None):
        super().__init__(parent)
        self.color = QColor(color).name() if QColor(color).isValid() else "#ffffff"
        self.setFixedSize(92, 28)
        self.setToolTip("Click: colour spectrum. Right-click: pick from the screen.")
        self._paint()
        self.clicked.connect(self._pick)

    def _paint(self):
        self.setText(self.color)
        self.setStyleSheet(
            f"QPushButton{{background:{self.color}; color:{_text_color(self.color)};"
            "border:1px solid rgba(23,22,15,0.35); border-radius:7px;"
            "font-family:'Cascadia Mono',Consolas,monospace; font-size:11px;}"
            "QPushButton:hover{border-color:rgba(23,22,15,0.6);}")

    def _set(self, color):
        if color and QColor(color).isValid():
            self.color = QColor(color).name()
            self._paint()

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Choose a colour")
        if c.isValid():
            self._set(c.name())
            self.changed.emit(self.color)

    def _from_screen(self):
        dlg = ScreenEyedropper(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.color:
            self._set(dlg.color.name())
            self.changed.emit(self.color)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self._from_screen()
            return
        super().mousePressEvent(event)


def _heading(text):
    lab = QLabel(text)
    lab.setObjectName("Hint")
    lab.setWordWrap(True)
    return lab


def _intro(text):
    lab = QLabel(text)
    lab.setObjectName("TabIntro")
    lab.setWordWrap(True)
    return lab


def _section(title):
    box = QGroupBox(title)
    form = QFormLayout(box)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
    form.setHorizontalSpacing(18)
    form.setVerticalSpacing(9)
    box.form = form
    return box


def _color_row(color):
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    sw = ColorSwatch(color)
    lay.addWidget(sw)
    lay.addStretch(1)
    return row, sw


class SettingsWindow(QDialog):
    def __init__(self, cfg=None, on_apply=None, on_sync=None, parent=None):
        super().__init__(parent)
        self.cfg = dict(cfg or load_config())
        self.on_apply = on_apply
        self.on_sync = on_sync
        self.calendars = [dict(c) for c in self.cfg.get("calendars", [])]
        self.setWindowTitle("Desktop Calendar - Settings")
        self.setMinimumSize(780, 640)
        self.setModal(False)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinimizeButtonHint)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setStyleSheet(settings_qss(self.cfg.get("accent", DEFAULT_ACCENT)))

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 18)
        root.setSpacing(12)

        head = QVBoxLayout()
        head.setSpacing(4)
        title = QLabel("Desktop Calendar")
        title.setObjectName("AppTitle")
        sub = QLabel("Pick a part on the left. Change what you need, then "
                     "press Save.")
        sub.setObjectName("AppSubtitle")
        sub.setWordWrap(True)
        head.addWidget(title)
        head.addWidget(sub)
        root.addLayout(head)

        hair = QFrame()
        hair.setObjectName("Hairline")
        hair.setFrameShape(QFrame.Shape.HLine)
        root.addWidget(hair)

        # Live preview at the top of the window.
        self.preview_shell = QFrame()
        self.preview_shell.setFixedHeight(250)
        self.preview_shell.setStyleSheet(
            "QFrame{background:#1d1b16; border:1px solid rgba(23,22,15,0.5);"
            "border-radius:15px;}"
            "QFrame QLabel{color:rgba(243,239,230,0.42); font-family:'Cascadia Mono',Consolas,monospace;"
            "font-size:10px; letter-spacing:1px;}")
        shell_lay = QVBoxLayout(self.preview_shell)
        shell_lay.setContentsMargins(0, 0, 0, 0)
        shell_lay.setSpacing(0)
        # title bar
        bar = QFrame()
        bar.setFixedHeight(30)
        bar.setStyleSheet("background:#26241e; border-bottom:1px solid rgba(0,0,0,0.3);"
                          "border-top-left-radius:15px; border-top-right-radius:15px;")
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(12, 0, 12, 0)
        bar_lay.setSpacing(6)
        for color in ("#d95b48", "#d7a53f", "#6a9b6e"):
            dot = QLabel("")
            dot.setFixedSize(9, 9)
            dot.setStyleSheet(f"background:{color}; border-radius:4px;")
            bar_lay.addWidget(dot)
        url = QLabel("DESKTOP")
        bar_lay.addWidget(url)
        bar_lay.addStretch(1)
        shell_lay.addWidget(bar)
        # wallpaper area
        self.preview_frame = QFrame()
        self.preview_frame.setStyleSheet(
            "background:"
            "radial-gradient(120% 90% at 18% 12%, #2c3e4a 0%, transparent 55%),"
            "radial-gradient(110% 100% at 82% 8%, #5a3a3d 0%, transparent 52%),"
            "radial-gradient(120% 120% at 60% 100%, #3c4a3c 0%, transparent 60%),"
            "linear-gradient(160deg, #1b2027 0%, #12130f 100%);"
            "border-bottom-left-radius:15px; border-bottom-right-radius:15px;")
        shell_lay.addWidget(self.preview_frame, 1)
        root.addWidget(self.preview_shell)

        body = QHBoxLayout()
        body.setSpacing(18)
        self.nav = QListWidget()
        self.nav.setObjectName("NavSidebar")
        self.nav.setFixedWidth(180)
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.addWidget(self.nav)

        right = QVBoxLayout()
        right.setSpacing(6)
        self.btn_back = QPushButton("<  Main settings")
        self.btn_back.setObjectName("BackLink")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(lambda: self.show_page(0))
        right.addWidget(self.btn_back)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        body.addLayout(right, 1)
        root.addLayout(body, 1)

        self._add_page("Main settings", self._main_tab)
        self._add_page("Placement", self._layout_tab)
        self._add_page("Clock", self._clock_tab)
        self._add_page("Colours", self._colour_tab)
        self._add_page("Calendars", self._calendar_sync_tab)
        self._add_page("Days", self._days_tab)
        self.nav.currentRowChanged.connect(self.show_page)
        self.show_page(0)
        self._capitalise_labels()

        buttons = QDialogButtonBox()
        self.btn_save = buttons.addButton("Save", QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_save.setObjectName("Primary")
        self.btn_apply = buttons.addButton("Apply", QDialogButtonBox.ButtonRole.ApplyRole)
        self.btn_cancel = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        self.btn_save.clicked.connect(self._save)
        self.btn_apply.clicked.connect(self._apply)
        self.btn_cancel.clicked.connect(self.reject)
        root.addWidget(buttons)

    # ---------- pages ----------
    def _add_page(self, title, builder):
        """Put one page in a scroll area and add its bubble to the sidebar."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(builder())
        self.stack.addWidget(area)
        item = QListWidgetItem(title)
        item.setTextAlignment(Qt.AlignmentFlag.AlignLeft |
                              Qt.AlignmentFlag.AlignVCenter)
        self.nav.addItem(item)

    def _capitalise_labels(self):
        """Give every label, tick box and button in this window capitals."""
        for box in self.findChildren(QGroupBox):
            box.setTitle(_caps(box.title()))
            form = box.layout()
            if not isinstance(form, QFormLayout):
                continue
            for row in range(form.rowCount()):
                item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                if item and item.widget() and isinstance(item.widget(), QLabel):
                    label = item.widget()
                    label.setText(_caps(label.text()))
        for tick in self.findChildren(QCheckBox):
            tick.setText(_caps(tick.text()))
        for button in self.findChildren(QPushButton):
            if not button.text() or button.text().startswith("#"):
                continue
            button.setText(_caps(button.text()))
        for i in range(self.nav.count()):
            item = self.nav.item(i)
            item.setText(_caps(item.text()))

    def show_page(self, index):
        """Show one part in this same window. Page 0 is the main page."""
        index = max(0, min(int(index), self.stack.count() - 1))
        self.stack.setCurrentIndex(index)
        if self.nav.currentRow() != index:
            self.nav.setCurrentRow(index)
        self.btn_back.setVisible(index != 0)

    def _main_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(14)
        v.addWidget(_intro("Pick a part on the left. It opens here, in this same "
                           "window. This page is always one click away."))
        for title, hint, idx in (
                ("Placement", "Corner card, full wallpaper or tray only, and "
                              "the screen it uses.", 1),
                ("Clock", "Show the clock, use 24-hour time, or drag it to a "
                          "new spot.", 2),
                ("Colours", "Paper panel, text colour, accent and task "
                            "colours.", 3),
                ("Calendars", "Add Google or .ics calendars and sync them.", 4),
                ("Days", "Open one day and plan its tasks.", 5)):
            card = _section(title)
            card.form.addRow(_heading(hint))
            btn = QPushButton("Open")
            btn.setMaximumWidth(110)
            btn.clicked.connect(lambda checked=False, i=idx: self.show_page(i))
            card.form.addRow("", btn)
            v.addWidget(card)
        v.addStretch(1)
        return page

    # ---------- tabs ----------
    def _layout_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(14)
        v.addWidget(_intro("Where the calendar sits on your screen, and how it "
                           "behaves when other windows open."))

        place = _section("Placement")
        self.cb_layout = QComboBox()
        self.cb_layout.addItem("Corner widget - a card in one corner", "corner")
        self.cb_layout.addItem("Full wallpaper - spreads over the whole screen", "fullwall")
        self.cb_layout.addItem("Tray only - hidden until you click the tray icon", "tray")
        place.form.addRow("Layout", self.cb_layout)

        self.cb_view = QComboBox()
        self.cb_view.addItem("Month - the whole month", "month")
        self.cb_view.addItem("Week - seven days with more room", "week")
        place.form.addRow("Calendar view", self.cb_view)

        self.cb_screen = QComboBox()
        from PyQt6.QtWidgets import QApplication
        for i, s in enumerate(QApplication.screens()):
            self.cb_screen.addItem(
                f"Screen {i + 1} - {s.name()} ({s.size().width()}x{s.size().height()})", i)
        place.form.addRow("Show on", self.cb_screen)
        place.form.addRow("", _heading("More than one monitor? Pick the screen here."))
        v.addWidget(place)

        behave = _section("Behaviour")
        self.cb_desktop_only = QCheckBox("Keep it on the desktop, behind other apps")
        self.cb_edge_snap = QCheckBox("Snap to screen edges when I drag it")
        self.cb_fade_in = QCheckBox("Fade in when it appears")
        self.cb_startup = QCheckBox("Start the app when I sign in to Windows")
        self.cb_dark_mode = QCheckBox("Use dark mode for this window")
        if not startup_available():
            self.cb_startup.setEnabled(False)
            self.cb_startup.setText("Start the app when I sign in (Windows only)")
        self.cb_icons_on_top = QCheckBox("Keep the desktop icons in front of it")
        self.cb_icons_on_top.setToolTip(
            "Full wallpaper only. The icons stay on top of the calendar. "
            "The calendar still takes clicks on its days.")
        behave.form.addRow(self.cb_desktop_only)
        behave.form.addRow(self.cb_icons_on_top)
        behave.form.addRow(self.cb_edge_snap)
        behave.form.addRow(self.cb_fade_in)
        behave.form.addRow(self.cb_startup)
        behave.form.addRow(self.cb_dark_mode)
        v.addWidget(behave)

        pos = _section("Position")
        reset = QPushButton("Put it back in the corner")
        reset.setMaximumWidth(220)
        reset.clicked.connect(self._reset_layout)
        pos.form.addRow("", reset)
        pos.form.addRow("", _heading("Drag the widget itself to move it. "
                                     "Drag the clock to move the clock."))
        v.addWidget(pos)
        v.addStretch(1)
        return page

    def _clock_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(14)
        v.addWidget(_intro("The clock above the month. Turn it off for a calendar only."))

        clock = _section("Clock")
        self.cb_show_clock = QCheckBox("Show the clock and the date line")
        self.cb_clock_24h = QCheckBox("Use 24-hour time (off shows 9:05 PM)")
        self.cb_clock_drag = QCheckBox("Let me drag the clock to a new spot")
        clock.form.addRow(self.cb_show_clock)
        clock.form.addRow(self.cb_clock_24h)
        clock.form.addRow(self.cb_clock_drag)
        reset = QPushButton("Reset clock position")
        reset.setMaximumWidth(190)
        reset.clicked.connect(self._reset_clock)
        clock.form.addRow("", reset)
        v.addWidget(clock)

        months = _section("Month")
        hint = "Click the small arrows next to the month to move one month. " \
               "Arrow keys work too."
        months.form.addRow(_heading(hint))
        v.addWidget(months)
        v.addStretch(1)
        return page

    def _colour_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(14)
        v.addWidget(_intro("The app starts fully transparent: your wallpaper shows "
                           "through. Turn the panel on only if you want a card "
                           "behind the text."))

        panel = _section("Background panel")
        self.cb_panel = QCheckBox("Show a paper panel behind the calendar")
        self.cb_panel.toggled.connect(self._panel_state)
        panel.form.addRow(self.cb_panel)
        row, self.sl_opacity, self.lbl_opacity = self._strength_row()
        panel.form.addRow("Panel strength", row)
        row, self.sw_start = _color_row(self.cfg.get("gradient_start", "#f3efe6"))
        panel.form.addRow("Top colour", row)
        row, self.sw_end = _color_row(self.cfg.get("gradient_end", "#e3dccb"))
        panel.form.addRow("Bottom colour", row)
        panel.form.addRow("", _heading("Off means no fill at all. The text sits "
                                       "straight on your wallpaper."))
        v.addWidget(panel)

        text = _section("Text")
        row, self.sw_text = _color_row(self.cfg.get("text_color", "#1c1a17"))
        text.form.addRow("Text colour", row)
        self.cb_auto_text = QCheckBox("Read the text colour from the wallpaper")
        self.cb_auto_text.setChecked(bool(self.cfg.get("auto_text", True)))
        self.cb_auto_text.toggled.connect(self._auto_text_state)
        text.form.addRow(self.cb_auto_text)
        self.sw_text.changed.connect(self._text_picked)
        self._auto_text_state(self.cb_auto_text.isChecked())
        self.cb_font = QComboBox()
        for f in self.cfg.get("fonts", ["Segoe UI"]):
            self.cb_font.addItem(f)
        text.form.addRow("Font", self.cb_font)
        self.spin_scale = QDoubleSpinBox()
        self.spin_scale.setRange(0.6, 2.0)
        self.spin_scale.setSingleStep(0.05)
        self.spin_scale.setDecimals(2)
        text.form.addRow("Font size", self.spin_scale)
        text.form.addRow("", _heading("On: light text on a dark wallpaper and dark "
                                      "text on a light one. Picking a colour "
                                      "here turns this off."))
        v.addWidget(text)

        accent = _section("Accent")
        row, self.sw_accent = _color_row(self.cfg.get("accent", DEFAULT_ACCENT))
        accent.form.addRow("Accent colour", row)
        accent.form.addRow("", _heading("Used for today's outline and the date "
                                        "line under the clock."))
        v.addWidget(accent)

        tasks = _section("Task colours")
        self.ed_palette = QLineEdit(", ".join(self.cfg.get("task_colors", [])))
        tasks.form.addRow("Palette", self.ed_palette)
        tasks.form.addRow("", _heading("Separate each colour with a comma, for "
                                       "example #c1442e, #3f5d4b."))
        v.addWidget(tasks)
        v.addStretch(1)
        return page

    def _calendar_sync_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(14)
        v.addWidget(_intro("Every calendar you add is shown together. One event "
                           "in two calendars stays one event."))

        goog = QHBoxLayout()
        goog.setSpacing(12)
        self.btn_google = QPushButton("Sign in with Google...")
        self.btn_google.setObjectName("Primary")
        self.btn_google.clicked.connect(self._google_login)
        self.lbl_google = QLabel("")
        self.lbl_google.setObjectName("Hint")
        self.lbl_google.setWordWrap(True)
        goog.addWidget(self.btn_google, 0)
        goog.addWidget(self.lbl_google, 1)
        v.addLayout(goog)

        apple_row = QHBoxLayout()
        apple_row.setSpacing(12)
        self.btn_apple = QPushButton("Sign in with Apple...")
        self.btn_apple.clicked.connect(self._apple_login)
        lbl_apple = QLabel("Apple iCloud: sign in with your Apple ID and an "
                           "app-specific password.")
        lbl_apple.setObjectName("Hint")
        lbl_apple.setWordWrap(True)
        apple_row.addWidget(self.btn_apple, 0)
        apple_row.addWidget(lbl_apple, 1)
        v.addLayout(apple_row)

        self.lst_cal = QListWidget()
        self.lst_cal.setMinimumHeight(140)
        self.lst_cal.itemChanged.connect(self._cal_checked)
        v.addWidget(self.lst_cal, 1)

        row = QHBoxLayout()
        rm = QPushButton("Remove selected")
        rm.clicked.connect(self._remove_cal)
        syn = QPushButton("Sync now")
        syn.clicked.connect(self._sync_now)
        clean = QPushButton("Remove duplicates")
        clean.clicked.connect(self._clean_now)
        row.addWidget(rm)
        row.addWidget(syn)
        row.addWidget(clean)
        row.addStretch(1)
        v.addLayout(row)

        add = _section("Add a calendar")
        self.ed_cal_name = QLineEdit()
        self.ed_cal_name.setPlaceholderText("Name, for example Work")
        self.cb_cal_type = QComboBox()
        for label, key in CAL_TYPES:
            self.cb_cal_type.addItem(label, key)
        self.cb_cal_type.currentIndexChanged.connect(self._type_changed)
        self.ed_cal_value = QLineEdit()
        self.ed_cal_value.setPlaceholderText("Calendar ID (usually primary)")
        self.sw_cal = ColorSwatch(ACCENT)
        choose = QPushButton("File...")
        choose.clicked.connect(self._choose_ics)
        value_row = QWidget()
        vl = QHBoxLayout(value_row)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.addWidget(self.ed_cal_value, 1)
        vl.addWidget(choose)
        add.form.addRow("Name", self.ed_cal_name)
        add.form.addRow("Type", self.cb_cal_type)
        add.form.addRow("Address", value_row)
        color_row = QWidget()
        cl = QHBoxLayout(color_row)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.sw_cal)
        cl.addStretch(1)
        add.form.addRow("Colour", color_row)
        btn_add = QPushButton("Add calendar")
        btn_add.setObjectName("Primary")
        btn_add.setMaximumWidth(190)
        btn_add.clicked.connect(self._add_cal)
        add.form.addRow("", btn_add)
        add.form.addRow("", _heading("Apple iCloud: on iCloud.com open Calendar, "
                                     "share a calendar, turn on Public Calendar, "
                                     "copy the link and paste it above."))
        v.addWidget(add)

        sync = _section("Sync")
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 720)
        self.spin_interval.setSuffix(" minutes")
        sync.form.addRow("Check for new events every", self.spin_interval)
        self.cb_dedupe = QCheckBox("Remove duplicate events from many calendars")
        sync.form.addRow(self.cb_dedupe)
        v.addWidget(sync)

        self._reload_cals()
        self._type_changed()
        return page

    def _days_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(14)
        v.addWidget(_intro("Open one day to plan it. Each day keeps its own list."))

        day = _section("Open a day")
        self.ed_date = QDateEdit(QDate.currentDate())
        self.ed_date.setCalendarPopup(True)
        self.ed_date.setDisplayFormat("dddd, d MMMM yyyy")
        day.form.addRow("Day", self.ed_date)
        btn = QPushButton("Open this day")
        btn.clicked.connect(self._open_day)
        day.form.addRow("", btn)
        day.form.addRow("", _heading("You can also click any day on the calendar."))
        v.addWidget(day)

        info = _section("In the day window")
        for line in ("Add: type a title, a time like 09:30, pick a colour, press Add.",
                     "Change: select a task, edit the fields, press Update selected.",
                     "Finish: tick the box next to a task.",
                     "Close: press Close. Nothing else changes."):
            lab = QLabel("- " + line)
            lab.setWordWrap(True)
            info.form.addRow(lab)
        v.addWidget(info)

        line = QFrame()
        line.setObjectName("Hairline")
        line.setFrameShape(QFrame.Shape.HLine)
        v.addWidget(line)
        count = QLabel(f"Tasks stored today: "
                       f"{len(tasks_for(QDate.currentDate().toString('yyyy-MM-dd')))}")
        count.setObjectName("Hint")
        v.addWidget(count)
        v.addStretch(1)
        return page

    # ---------- small helpers ----------
    def _strength_row(self):
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setMinimumWidth(160)
        val = QLabel("0%")
        val.setObjectName("FieldHint")
        val.setFixedWidth(42)
        slider.valueChanged.connect(lambda n: val.setText(f"{n}%"))
        lay.addWidget(slider, 1)
        lay.addWidget(val)
        return row, slider, val

    def _auto_text_state(self, on):
        """Automatic: the wallpaper decides. Off: the swatch decides."""
        self.sw_text.setEnabled(not on)

    def _text_picked(self, color):
        if self.cb_auto_text.isChecked():
            self.cb_auto_text.setChecked(False)

    def _panel_state(self):
        on = self.cb_panel.isChecked()
        if on and self.sl_opacity.value() == 0:
            self.sl_opacity.setValue(72)
        for w in (self.sl_opacity, self.lbl_opacity, self.sw_start, self.sw_end):
            w.setEnabled(on)

    # ---------- live preview ----------
    def _init_preview(self):
        if getattr(self, "_preview_ov", None) is not None:
            return
        try:
            preview_cfg = dict(self.cfg)
            preview_cfg["layout"] = "corner"
            ov = Overlay(desktop_mode=False)
            ov.hide()
            ov.setParent(self.preview_frame)
            ov.layout_mode = "corner"
            ov.cfg = preview_cfg
            try:
                ov._timer.stop()
                ov._desk_timer.stop()
                ov._sync_timer.stop()
            except Exception:
                pass
            ov.setGeometry(0, 0, self.preview_frame.width(),
                           self.preview_frame.height())
            ov.show()
            self._preview_ov = ov
        except Exception:
            self._preview_ov = None

    def _wire_preview(self):
        signals = []
        for w in (self.cb_layout, self.cb_view, self.cb_screen,
                  self.cb_desktop_only, self.cb_edge_snap, self.cb_fade_in,
                  self.cb_startup, self.cb_icons_on_top, self.cb_show_clock,
                  self.cb_clock_24h, self.cb_clock_drag, self.cb_dedupe,
                  self.cb_panel, self.cb_auto_text, self.cb_font):
            try:
                w.currentIndexChanged.connect(self._update_preview)
            except Exception:
                pass
            try:
                w.toggled.connect(self._update_preview)
            except Exception:
                pass
            try:
                w.currentTextChanged.connect(self._update_preview)
            except Exception:
                pass
        for w in (self.sl_opacity,):
            try:
                w.valueChanged.connect(self._update_preview)
            except Exception:
                pass
        for w in (self.spin_interval, self.spin_scale):
            try:
                w.valueChanged.connect(self._update_preview)
            except Exception:
                pass
        for w in (self.sw_start, self.sw_end, self.sw_text, self.sw_accent,
                  self.sw_cal):
            try:
                w.changed.connect(self._update_preview)
            except Exception:
                pass
        try:
            self.ed_palette.textChanged.connect(self._update_preview)
        except Exception:
            pass

    def _update_preview(self):
        ov = getattr(self, "_preview_ov", None)
        if ov is None:
            return
        try:
            c = self.collect()
            ov.cfg = c
            ov.layout_mode = c.get("layout", "corner")
            ov._clock_offset = ov._clock_offset_for(
                ov.layout_mode, c.get("view", "month"))
            ov.resize(self.preview_frame.width(), self.preview_frame.height())
            ov.setGeometry(0, 0, self.preview_frame.width(),
                           self.preview_frame.height())
            ov.update()
        except Exception:
            pass

    # ---------- load current values ----------
    def load_values(self):
        c = self.cfg
        self.cb_show_clock.setChecked(bool(c.get("show_clock", True)))
        self.cb_clock_24h.setChecked(bool(c.get("clock_24h", True)))
        self.cb_clock_drag.setChecked(bool(c.get("clock_draggable", True)))
        self.spin_interval.setValue(int(c.get("sync_interval_minutes", 15)))
        self.cb_dedupe.setChecked(bool(c.get("dedupe_sync", True)))
        idx = self.cb_layout.findData(c.get("layout", "corner"))
        self.cb_layout.setCurrentIndex(max(0, idx))
        self.sl_opacity.setValue(int(round(float(c.get("opacity", 0.0)) * 100)))
        self.cb_edge_snap.setChecked(bool(c.get("edge_snap", True)))
        self.cb_fade_in.setChecked(bool(c.get("fade_in", True)))
        self.cb_desktop_only.setChecked(bool(c.get("desktop_only", True)))
        self.cb_icons_on_top.setChecked(bool(c.get("keep_icons_on_top", False)))
        idx = self.cb_view.findData(c.get("view", "month"))
        self.cb_view.setCurrentIndex(max(0, idx))
        if self.cb_startup.isEnabled():
            self.cb_startup.setChecked(bool(c.get("start_with_windows", False)))
        self.cb_dark_mode.setChecked(bool(c.get("dark_mode", False)))
        f = c.get("font_family", "Segoe UI")
        if self.cb_font.findText(f) < 0:
            self.cb_font.addItem(f)
        self.cb_font.setCurrentText(f)
        self.spin_scale.setValue(float(c.get("font_scale", 1.0)))
        self.cb_screen.setCurrentIndex(min(int(c.get("screen_index", 0)),
                                           max(0, self.cb_screen.count() - 1)))
        self.cb_panel.setChecked(bool(c.get("gradient_enabled", False)))
        self.sw_start._set(c.get("gradient_start", "#f3efe6"))
        self.sw_end._set(c.get("gradient_end", "#e3dccb"))
        self.sw_text._set(c.get("text_color", "#1c1a17"))
        self.cb_auto_text.setChecked(bool(c.get("auto_text", True)))
        self._auto_text_state(self.cb_auto_text.isChecked())
        self.sw_accent._set(c.get("accent", DEFAULT_ACCENT))
        self.ed_palette.setText(", ".join(c.get("task_colors", [])))
        self._panel_state()
        self._reload_cals()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_values()
        apply_dark_title_bar(self)
        if self.cfg.get("dark_mode"):
            self.setStyleSheet("QWidget{background:#1a1a1a;color:#f3efe6;}")
        self._init_preview()
        self._wire_preview()
        self._update_preview()

    # ---------- calendars list ----------
    def _reload_cals(self):
        self.lst_cal.blockSignals(True)
        self.lst_cal.clear()
        for cal in self.calendars:
            text = f"{cal.get('name', 'Calendar')}  -  {cal.get('value', '')}"
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if cal.get("enabled", True)
                               else Qt.CheckState.Unchecked)
            item.setForeground(QColor(cal.get("color", ACCENT)))
            self.lst_cal.addItem(item)
        self.lst_cal.blockSignals(False)
        self._google_state()

    def _google_state(self):
        """Text next to the Google button. No network call here."""
        try:
            from integrations import google_auth as ga
            if not ga.has_client():
                self.btn_google.setText("Sign In With Google...")
                self.lbl_google.setText("Google is not connected yet. The button "
                                        "walks you through the setup.")
            elif os.path.exists(ga.TOKEN_PATH):
                self.btn_google.setText("Google Calendars...")
                self.lbl_google.setText("Google is connected on this computer. "
                                        "Your calendars are already added. "
                                        "Press the button for more calendars or "
                                        "to sign out.")
            elif ga.uses_app_key():
                self.btn_google.setText("Sign In With Google...")
                self.lbl_google.setText("Not connected. Press the button, choose "
                                        "your account in the browser and press "
                                        "Allow. That is all.")
            else:
                self.btn_google.setText("Finish Google Sign-In...")
                self.lbl_google.setText("The key file is saved. Sign in once to "
                                        "finish.")
        except Exception:
            self.lbl_google.setText("")

    def _google_login(self):
        from ui.google_login import GoogleLoginDialog
        dlg = GoogleLoginDialog(self, self.cfg.get("accent", DEFAULT_ACCENT))
        if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.selected_calendars:
            return
        for cal in dlg.selected_calendars:
            same = [c for c in self.calendars
                    if c.get("type") == "google" and c.get("value") == cal["value"]]
            if same:
                same[0]["enabled"] = True
            else:
                self.calendars.append(cal)
        self._reload_cals()
        self._apply(quiet=True)
        if self.on_sync:
            self.on_sync()

    def _apple_login(self):
        user, ok = QInputDialog.getText(
            self, "Apple Sign In", "Apple ID (email):")
        if not ok or not user.strip():
            return
        pwd, ok = QInputDialog.getText(
            self, "Apple Sign In",
            "App-specific password (from account.apple.com):",
            QLineEdit.EchoMode.Password)
        if not ok or not pwd.strip():
            return
        try:
            cals = apple_list_calendars(user.strip(), pwd.strip())
        except Exception as e:
            QMessageBox.warning(self, "Apple Sign In",
                                "Could not sign in: " + str(e))
            return
        for name, url in cals:
            same = [c for c in self.calendars
                    if c.get("type") == "apple" and c.get("value") == url]
            if same:
                same[0]["enabled"] = True
                same[0]["apple_user"] = user.strip()
                same[0]["apple_pass"] = pwd.strip()
            else:
                self.calendars.append({"name": name or "Apple Calendar",
                                       "type": "apple", "value": url,
                                       "color": "#9ece6a", "enabled": True,
                                       "apple_user": user.strip(),
                                       "apple_pass": pwd.strip()})
        self._reload_cals()
        self._apply(quiet=True)
        if self.on_sync:
            self.on_sync()

    def _cal_checked(self, item):
        i = self.lst_cal.row(item)
        if 0 <= i < len(self.calendars):
            self.calendars[i]["enabled"] = item.checkState() == Qt.CheckState.Checked

    def _type_changed(self, *args):
        is_google = self.cb_cal_type.currentData() == "google"
        self.ed_cal_value.setPlaceholderText(
            "Calendar ID (usually primary)" if is_google
            else "https://... .ics or C:\\path\\file.ics")

    def _choose_ics(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose an .ics file", "",
                                              "Calendar files (*.ics);;All files (*)")
        if path:
            self.ed_cal_value.setText(path)
            if not self.ed_cal_name.text().strip():
                self.ed_cal_name.setText(os.path.basename(path))

    def _add_cal(self):
        value = self.ed_cal_value.text().strip()
        if not value:
            QMessageBox.warning(self, "Missing address",
                                "Type the calendar address, or choose an .ics file.")
            return
        ctype = self.cb_cal_type.currentData()
        name = self.ed_cal_name.text().strip() or (
            "Google Calendar" if ctype == "google" else "Calendar")
        self.calendars.append({"name": name, "type": ctype, "value": value,
                               "color": self.sw_cal.color, "enabled": True})
        self.ed_cal_name.clear()
        self.ed_cal_value.clear()
        self._reload_cals()

    def _remove_cal(self):
        i = self.lst_cal.currentRow()
        if 0 <= i < len(self.calendars):
            del self.calendars[i]
            self._reload_cals()

    def _sync_now(self):
        self._apply(quiet=True)
        if self.on_sync:
            self.on_sync()
            QMessageBox.information(self, "Sync", "Sync started. Events update in a moment.")
        else:
            QMessageBox.information(self, "Sync", "Save first, then sync from the tray menu.")

    def _clean_now(self):
        n = dedupe_all()
        QMessageBox.information(self, "Duplicates", f"Removed {n} duplicate task(s).")
        if self.on_apply:
            self.on_apply(self.cfg)

    def _open_day(self):
        date_str = self.ed_date.date().toString("yyyy-MM-dd")
        dlg = DayDetailDialog(self, date_str, self.cfg)
        dlg.exec()
        if self.on_apply:
            self.on_apply(self.cfg)

    def _reset_clock(self):
        self.cfg["clock_pos"] = None

    def _reset_layout(self):
        self.cfg["window_pos"] = None
        if self.on_apply:
            self.on_apply(self.cfg)

    # ---------- save ----------
    def collect(self):
        c = dict(self.cfg)
        c["show_clock"] = self.cb_show_clock.isChecked()
        c["clock_24h"] = self.cb_clock_24h.isChecked()
        c["clock_draggable"] = self.cb_clock_drag.isChecked()
        c["sync_interval_minutes"] = int(self.spin_interval.value())
        c["dedupe_sync"] = self.cb_dedupe.isChecked()
        c["layout"] = self.cb_layout.currentData() or "corner"
        c["opacity"] = self.sl_opacity.value() / 100.0
        c["edge_snap"] = self.cb_edge_snap.isChecked()
        c["fade_in"] = self.cb_fade_in.isChecked()
        c["desktop_only"] = self.cb_desktop_only.isChecked()
        c["keep_icons_on_top"] = self.cb_icons_on_top.isChecked()
        c["view"] = self.cb_view.currentData() or "month"
        c["start_with_windows"] = self.cb_startup.isChecked()
        c["dark_mode"] = self.cb_dark_mode.isChecked()
        c["font_family"] = self.cb_font.currentText() or "Segoe UI"
        c["font_scale"] = float(self.spin_scale.value())
        c["screen_index"] = max(0, self.cb_screen.currentIndex())
        c["gradient_enabled"] = self.cb_panel.isChecked()
        c["gradient_start"] = self.sw_start.color
        c["gradient_end"] = self.sw_end.color
        c["text_color"] = self.sw_text.color
        c["auto_text"] = self.cb_auto_text.isChecked()
        c["accent"] = self.sw_accent.color
        palette = [p.strip() for p in self.ed_palette.text().split(",") if p.strip()]
        if palette:
            c["task_colors"] = palette
        c["calendars"] = [dict(x) for x in self.calendars]
        c["source_colors"] = {
            calendar_source(x): x.get("color", ACCENT) for x in self.calendars
        }
        return c

    def _apply(self, quiet=False):
        self.cfg = self.collect()
        save_config(self.cfg)
        if self.cb_startup.isEnabled():
            set_startup(self.cb_startup.isChecked())
        if self.on_apply:
            self.on_apply(self.cfg)
        if not quiet:
            self.btn_apply.setEnabled(False)
        return self.cfg

    def _save(self):
        self._apply()
        self.accept()
