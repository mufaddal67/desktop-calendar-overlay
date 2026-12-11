"""Settings window: every option in one clean place, split into sections."""
import os
import sys

from PyQt6.QtCore import Qt, QDate
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QVBoxLayout,
                             QHBoxLayout, QFormLayout, QGroupBox, QLabel,
                             QCheckBox, QComboBox, QLineEdit, QPushButton,
                             QListWidget, QListWidgetItem, QSpinBox,
                             QDoubleSpinBox, QSlider, QTabWidget, QWidget,
                             QDateEdit, QColorDialog, QMessageBox, QFileDialog,
                             QFrame)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import load as load_config, save as save_config, calendar_source
from storage import dedupe_all, tasks_for
from ui.overlay import DayDetailDialog, ScreenEyedropper
from ui.theme import settings_qss, apply_dark_title_bar

CAL_TYPES = [("Google Calendar", "google"),
             ("iCal / Outlook (.ics URL or file)", "ics")]


def _text_color(bg):
    c = QColor(bg)
    if not c.isValid():
        return "#ffffff"
    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return "#101018" if lum > 150 else "#ffffff"


class ColorSwatch(QPushButton):
    """Colour button. Click opens the spectrum, right-click uses the dropper."""

    def __init__(self, color="#ffffff", parent=None):
        super().__init__(parent)
        self.color = QColor(color).name() if QColor(color).isValid() else "#ffffff"
        self.setFixedSize(86, 26)
        self.setToolTip("Click: colour spectrum. Right-click: pick from the screen.")
        self._paint()
        self.clicked.connect(self._pick)

    def _paint(self):
        self.setText(self.color)
        self.setStyleSheet(
            f"background:{self.color}; color:{_text_color(self.color)};"
            "border:1px solid rgba(120,120,130,0.8); border-radius:5px;"
            "font-size:11px;")

    def _set(self, color):
        if color and QColor(color).isValid():
            self.color = QColor(color).name()
            self._paint()

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Choose a colour")
        if c.isValid():
            self._set(c.name())

    def _from_screen(self):
        dlg = ScreenEyedropper(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.color:
            self._set(dlg.color.name())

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


def _section(title):
    box = QGroupBox(title)
    form = QFormLayout(box)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
    form.setHorizontalSpacing(18)
    form.setVerticalSpacing(8)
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
        self.setMinimumSize(700, 640)
        self.setModal(False)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setStyleSheet(settings_qss(self.cfg.get("accent", "#7aa2f7")))

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(14)

        head = QVBoxLayout()
        head.setSpacing(3)
        title = QLabel("Desktop Calendar")
        title.setObjectName("AppTitle")
        sub = QLabel("Change anything below, then press Save.  "
                      "Colour boxes: click for the spectrum, right-click to pick from the screen.")
        sub.setObjectName("AppSubtitle")
        sub.setWordWrap(True)
        head.addWidget(title)
        head.addWidget(sub)
        root.addLayout(head)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        root.addWidget(self.tabs, 1)
        self.tabs.addTab(self._clock_tab(), "Clock")
        self.tabs.addTab(self._calendar_tab(), "Calendar")
        self.tabs.addTab(self._colour_tab(), "Colours")
        self.tabs.addTab(self._calendar_sync_tab(), "Calendars")
        self.tabs.addTab(self._days_tab(), "Days")

        buttons = QDialogButtonBox()
        self.btn_save = buttons.addButton("Save", QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_save.setObjectName("Primary")
        self.btn_apply = buttons.addButton("Apply", QDialogButtonBox.ButtonRole.ApplyRole)
        self.btn_cancel = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        self.btn_save.clicked.connect(self._save)
        self.btn_apply.clicked.connect(self._apply)
        self.btn_cancel.clicked.connect(self.reject)
        root.addWidget(buttons)

    # ---------- tabs ----------
    def _clock_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)

        clock = _section("Clock")
        self.cb_show_clock = QCheckBox("Show the clock and date")
        self.cb_clock_24h = QCheckBox("Use 24-hour time (off = 12-hour time)")
        self.cb_clock_drag = QCheckBox("Let me drag the clock")
        clock.form.addRow(self.cb_show_clock)
        clock.form.addRow(self.cb_clock_24h)
        clock.form.addRow(self.cb_clock_drag)
        reset = QPushButton("Reset clock position")
        reset.setMaximumWidth(190)
        reset.clicked.connect(self._reset_clock)
        clock.form.addRow("", reset)
        v.addWidget(clock)

        sync = _section("Sync")
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 720)
        self.spin_interval.setSuffix(" minutes")
        sync.form.addRow("Sync every", self.spin_interval)
        self.cb_dedupe = QCheckBox("Remove duplicate events from many calendars")
        sync.form.addRow(self.cb_dedupe)
        v.addWidget(sync)
        v.addStretch(1)
        return page

    def _calendar_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)

        layout = _section("Layout and size")
        self.cb_layout = QComboBox()
        self.cb_layout.addItem("Corner widget", "corner")
        self.cb_layout.addItem("Full wallpaper", "fullwall")
        self.cb_layout.addItem("Tray only (hidden until clicked)", "tray")
        layout.form.addRow("Layout", self.cb_layout)
        self.spin_opacity = QSlider(Qt.Orientation.Horizontal)
        self.spin_opacity.setRange(0, 100)
        layout.form.addRow("Background strength", self.spin_opacity)
        self.cb_edge_snap = QCheckBox("Snap to screen edges")
        self.cb_fade_in = QCheckBox("Fade in when shown")
        self.cb_wall_click = QCheckBox("Let me click days on the wallpaper")
        self.cb_desktop_only = QCheckBox("Stay on the desktop (never in front of other apps)")
        layout.form.addRow(self.cb_edge_snap)
        layout.form.addRow(self.cb_fade_in)
        layout.form.addRow(self.cb_wall_click)
        layout.form.addRow(self.cb_desktop_only)
        v.addWidget(layout)

        text = _section("Text")
        self.cb_font = QComboBox()
        for f in self.cfg.get("fonts", ["Segoe UI"]):
            self.cb_font.addItem(f)
        text.form.addRow("Font", self.cb_font)
        self.spin_scale = QDoubleSpinBox()
        self.spin_scale.setRange(0.6, 2.0)
        self.spin_scale.setSingleStep(0.05)
        self.spin_scale.setDecimals(2)
        text.form.addRow("Font scale", self.spin_scale)
        v.addWidget(text)

        screen = _section("Screen")
        self.cb_screen = QComboBox()
        from PyQt6.QtWidgets import QApplication
        for i, s in enumerate(QApplication.screens()):
            self.cb_screen.addItem(f"{i + 1}. {s.name()} ({s.size().width()}x{s.size().height()})", i)
        screen.form.addRow("Show on", self.cb_screen)
        v.addWidget(screen)
        v.addStretch(1)
        return page

    def _colour_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)

        back = _section("Wallpaper panel")
        self.cb_gradient = QCheckBox("Show the gradient background")
        back.form.addRow(self.cb_gradient)
        row, self.sw_start = _color_row(self.cfg.get("gradient_start", "#232844"))
        back.form.addRow("Gradient start", row)
        row, self.sw_end = _color_row(self.cfg.get("gradient_end", "#10121c"))
        back.form.addRow("Gradient end", row)
        v.addWidget(back)

        accent = _section("Accent")
        row, self.sw_accent = _color_row(self.cfg.get("accent", "#7aa2f7"))
        accent.form.addRow("Accent colour", row)
        accent.form.addRow("", _heading("Used for today's outline and dots."))
        v.addWidget(accent)

        tasks = _section("Task colours")
        self.ed_palette = QLineEdit(", ".join(self.cfg.get("task_colors", [])))
        tasks.form.addRow("Palette", self.ed_palette)
        tasks.form.addRow("", _heading("Separate each colour with a comma, for example #7aa2f7, #9ece6a."))
        v.addWidget(tasks)
        v.addStretch(1)
        return page

    def _calendar_sync_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)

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

        hint = QLabel("Add as many calendars as you want. Events from every calendar "
                      "are shown together. The same event from two calendars is kept once.")
        hint.setWordWrap(True)
        hint.setObjectName("Hint")
        v.addWidget(hint)

        self.lst_cal = QListWidget()
        self.lst_cal.setMinimumHeight(150)
        self.lst_cal.itemChanged.connect(self._cal_checked)
        v.addWidget(self.lst_cal, 1)

        row = QHBoxLayout()
        rm = QPushButton("Remove selected")
        rm.clicked.connect(self._remove_cal)
        syn = QPushButton("Sync now")
        syn.clicked.connect(self._sync_now)
        clean = QPushButton("Remove duplicates now")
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
        self.sw_cal = ColorSwatch("#7aa2f7")
        self.cb_cal_type.currentIndexChanged.connect(self._type_changed)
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
        v.addWidget(add)

        self._reload_cals()
        self._type_changed()
        return page

    def _days_tab(self):
        page = QWidget()
        v = QVBoxLayout(page)

        day = _section("Fill in a day")
        self.ed_date = QDateEdit(QDate.currentDate())
        self.ed_date.setCalendarPopup(True)
        self.ed_date.setDisplayFormat("dddd, d MMMM yyyy")
        day.form.addRow("Day", self.ed_date)
        btn = QPushButton("Open this day")
        btn.clicked.connect(self._open_day)
        day.form.addRow("", btn)
        day.form.addRow("", _heading("You can also click any day on the calendar to open it."))
        v.addWidget(day)

        info = _section("Day view")
        for line in ("Add: type a title, a time like 09:30, pick a colour, press Add.",
                     "Change: select a task, edit the fields, press Update selected.",
                     "Finish: tick the box next to a task.",
                     "Close: press Close or Cancel. Nothing else changes."):
            lab = QLabel("- " + line)
            lab.setWordWrap(True)
            info.form.addRow(lab)
        v.addWidget(info)
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        v.addWidget(line)
        count = QLabel(f"Tasks stored today: {len(tasks_for(QDate.currentDate().toString('yyyy-MM-dd')))}")
        count.setStyleSheet("opacity:0.7;")
        v.addWidget(count)
        v.addStretch(1)
        return page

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
        self.spin_opacity.setValue(int(round(float(c.get("opacity", 0.72)) * 100)))
        self.cb_edge_snap.setChecked(bool(c.get("edge_snap", True)))
        self.cb_fade_in.setChecked(bool(c.get("fade_in", True)))
        self.cb_wall_click.setChecked(bool(c.get("fullwall_clickable", False)))
        self.cb_desktop_only.setChecked(bool(c.get("desktop_only", True)))
        f = c.get("font_family", "Segoe UI")
        if self.cb_font.findText(f) < 0:
            self.cb_font.addItem(f)
        self.cb_font.setCurrentText(f)
        self.spin_scale.setValue(float(c.get("font_scale", 1.0)))
        self.cb_screen.setCurrentIndex(min(int(c.get("screen_index", 0)),
                                           max(0, self.cb_screen.count() - 1)))
        self.cb_gradient.setChecked(bool(c.get("gradient_enabled", True)))
        self.sw_start._set(c.get("gradient_start", "#232844"))
        self.sw_end._set(c.get("gradient_end", "#10121c"))
        self.sw_accent._set(c.get("accent", "#7aa2f7"))
        self.ed_palette.setText(", ".join(c.get("task_colors", [])))
        self._reload_cals()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_values()
        apply_dark_title_bar(self)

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
            item.setForeground(QColor(cal.get("color", "#7aa2f7")))
            self.lst_cal.addItem(item)
        self.lst_cal.blockSignals(False)
        self._google_state()

    def _google_state(self):
        """Text next to the Google button. No network call here."""
        try:
            from integrations import google_auth as ga
            if not ga.has_client():
                self.btn_google.setText("Sign in with Google...")
                self.lbl_google.setText("Google is not connected yet. The button "
                                        "walks you through the setup.")
            elif os.path.exists(ga.TOKEN_PATH):
                self.btn_google.setText("Google calendars...")
                self.lbl_google.setText("Google is connected on this computer. "
                                        "Your calendars are already added. "
                                        "Press the button for more calendars or "
                                        "to sign out.")
            elif ga.uses_app_key():
                self.btn_google.setText("Sign in with Google...")
                self.lbl_google.setText("Not connected. Press the button, choose "
                                        "your account in the browser and press "
                                        "Allow. That is all.")
            else:
                self.btn_google.setText("Finish Google sign-in...")
                self.lbl_google.setText("The key file is saved. Sign in once to "
                                        "finish.")
        except Exception:
            self.lbl_google.setText("")

    def _google_login(self):
        from ui.google_login import GoogleLoginDialog
        dlg = GoogleLoginDialog(self, self.cfg.get("accent", "#7aa2f7"))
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
        name = self.ed_cal_name.text().strip() or ("Google Calendar" if ctype == "google" else "Calendar")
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
        self.cfg["window_pos"] = None

    # ---------- save ----------
    def collect(self):
        c = dict(self.cfg)
        c["show_clock"] = self.cb_show_clock.isChecked()
        c["clock_24h"] = self.cb_clock_24h.isChecked()
        c["clock_draggable"] = self.cb_clock_drag.isChecked()
        c["sync_interval_minutes"] = int(self.spin_interval.value())
        c["dedupe_sync"] = self.cb_dedupe.isChecked()
        c["layout"] = self.cb_layout.currentData() or "corner"
        c["opacity"] = self.spin_opacity.value() / 100.0
        c["edge_snap"] = self.cb_edge_snap.isChecked()
        c["fade_in"] = self.cb_fade_in.isChecked()
        c["fullwall_clickable"] = self.cb_wall_click.isChecked()
        c["desktop_only"] = self.cb_desktop_only.isChecked()
        c["font_family"] = self.cb_font.currentText() or "Segoe UI"
        c["font_scale"] = float(self.spin_scale.value())
        c["screen_index"] = max(0, self.cb_screen.currentIndex())
        c["gradient_enabled"] = self.cb_gradient.isChecked()
        c["gradient_start"] = self.sw_start.color
        c["gradient_end"] = self.sw_end.color
        c["accent"] = self.sw_accent.color
        palette = [p.strip() for p in self.ed_palette.text().split(",") if p.strip()]
        if palette:
            c["task_colors"] = palette
        c["calendars"] = [dict(x) for x in self.calendars]
        c["source_colors"] = {
            calendar_source(x): x.get("color", "#7aa2f7") for x in self.calendars
        }
        return c

    def _apply(self, quiet=False):
        self.cfg = self.collect()
        save_config(self.cfg)
        if self.on_apply:
            self.on_apply(self.cfg)
        if not quiet:
            self.btn_apply.setEnabled(False)
        return self.cfg

    def _save(self):
        self._apply()
        self.accept()
