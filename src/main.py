import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt, QRect
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu
from PyQt6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor, QFont

QApplication.setHighDpiScaleFactorRoundingPolicy(
    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

from ui.overlay import Overlay
from ui.settings import SettingsWindow
from ui.theme import settings_qss, DEFAULT_ACCENT
from ui.update_checker import UpdateCheckThread, open_release_page
from ui.whats_new import notes_for
from ui import startup
from ui.register_app import ensure_registered
from config import load as load_config, save as save_config
from version import __version__


def _tray_icon(accent=DEFAULT_ACCENT):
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


def _cleanup_old_files():
    """Remove leftover files from older versions and failed updates."""
    import tempfile, glob
    # Temp files left by the updater.
    for name in ("DesktopCalendar-Windows_new.exe", "dc_update.bat"):
        try:
            p = os.path.join(tempfile.gettempdir(), name)
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass
    # Old exe copies sitting next to the running one (e.g. a downloaded
    # older version that was never removed).
    try:
        if getattr(sys, "frozen", False):
            folder = os.path.dirname(sys.executable)
            current = os.path.basename(sys.executable).lower()
            for p in glob.glob(os.path.join(folder, "DesktopCalendar*.exe")):
                if os.path.basename(p).lower() == current:
                    continue
                try:
                    os.remove(p)
                except Exception:
                    pass
    except Exception:
        pass


def _ensure_single_instance():
    """Return True when this is the only running copy.

    A second copy would draw a second tray icon, so it exits at once.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            mutex = kernel32.CreateMutexW(None, False,
                                          "DesktopCalendar_SingleInstance")
            if mutex and ctypes.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
                return False
            # Keep the handle alive for the whole process.
            _ensure_single_instance._mutex = mutex
            return True
        except Exception:
            return True
    # macOS / others: best-effort lock file.
    import tempfile
    try:
        lock = os.path.join(tempfile.gettempdir(), ".desktop_calendar.lock")
        if os.path.exists(lock):
            try:
                with open(lock) as f:
                    pid = int(f.read().strip())
                # Check if that process is still alive.
                try:
                    os.kill(pid, 0)
                    return False
                except OSError:
                    pass
            except Exception:
                pass
        with open(lock, "w") as f:
            f.write(str(os.getpid()))
        return True
    except Exception:
        return True


def main():
    _cleanup_old_files()
    if not _ensure_single_instance():
        return
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    try:
        import os as _os, sys as _sys
        _base = getattr(_sys, "_MEIPASS", _os.path.dirname(_os.path.abspath(__file__)))
        _icon = _os.path.join(_base, "assets", "icon.png")
        if _os.path.exists(_icon):
            from PyQt6.QtGui import QIcon
            app.setWindowIcon(QIcon(_icon))
    except Exception:
        pass
    import os as _os
    _config_path = _os.path.join(_os.path.expanduser("~"), ".desktop_calendar.json")
    _first_run = not _os.path.exists(_config_path)
    cfg = load_config()
    # Open on sign-in by default, so the calendar is there after a reboot.
    if _first_run:
        cfg["start_with_windows"] = True
        try:
            from ui.startup import set_enabled as _set_startup
            _set_startup(True)
        except Exception:
            pass
    # Make sure the app shows up in the Start menu / Spotlight even when it
    # is not running.
    try:
        ensure_registered()
    except Exception:
        pass
    # On the very first launch, read the wallpaper and pick an accent that
    # opposes it, so the app stays legible.
    if _first_run:
        try:
            from ui.wallpaper import auto_accent
            _screen = app.primaryScreen()
            if _screen is not None:
                _accent = auto_accent(_screen.geometry(), _screen)
                if _accent:
                    cfg["accent"] = _accent
                    save_config(cfg)
        except Exception:
            pass
    ov = Overlay(desktop_mode=True)

    tray = QSystemTrayIcon(_tray_icon(cfg.get("accent", DEFAULT_ACCENT)))
    def _status_cb(text):
        state = "Edit mode: on" if ov.edit_mode else "Edit mode: off (view only)"
        tray.setToolTip((text or "Desktop Calendar") + "  -  " + state)

    tray.setToolTip("Desktop Calendar  -  Edit mode: off (view only)")
    ov.status_callback = _status_cb
    menu = QMenu()
    menu.setStyleSheet(settings_qss(cfg.get("accent", DEFAULT_ACCENT)))
    act_settings = QAction("Settings...")
    menu.addAction(act_settings)
    menu.addSeparator()
    act_edit = QAction("Toggle edit mode")
    act_edit.setCheckable(True)
    act_edit.setChecked(False)
    act_sync = QAction("Sync calendars")
    act_show = QAction("Show / Hide")
    act_layout = QMenu("Layout", menu)
    _layout_actions = {}
    for m in ("corner", "fullwall", "tray"):
        a = QAction(m, act_layout)
        a.setCheckable(True)
        a.setChecked(m == cfg.get("layout", "corner"))
        _layout_actions[m] = a

        def _choose(mode=m):
            ov.set_layout(mode)
            for mm, aa in _layout_actions.items():
                aa.setChecked(mm == mode)

        a.triggered.connect(_choose)
        act_layout.addAction(a)

    def _update_layout_checks(mode):
        for mm, aa in _layout_actions.items():
            aa.setChecked(mm == mode)

    ov.layout_callback = _update_layout_checks
    act_view = QMenu("View", menu)
    for label, key in (("Month", "month"), ("Week", "week")):
        a = QAction(label, act_view)
        a.triggered.connect(lambda checked=False, v=key: ov.set_view(v))
        act_view.addAction(a)
    act_startup = QAction("Start with Windows")
    act_startup.setCheckable(True)
    act_startup.setChecked(bool(cfg.get("start_with_windows", False)))
    act_startup.setEnabled(startup.is_available())
    act_startup.triggered.connect(lambda checked: _set_startup(ov, checked))
    act_font = QMenu("Font", menu)
    for f in cfg.get("fonts", ["Segoe UI"]):
        a = QAction(f, act_font)
        a.triggered.connect(lambda checked=False, font=f: _set_font(ov, font))
        act_font.addAction(a)
    # Colour options live in Settings now.
    act_clock = QAction("12-hour clock")
    act_clock.setCheckable(True)
    act_clock.setChecked(not cfg.get("clock_24h", True))
    act_clock.triggered.connect(lambda checked: _set_clock(ov, not checked))
    act_grad = QAction("Show paper panel background")
    act_grad.setCheckable(True)
    act_grad.setChecked(cfg.get("gradient_enabled", False))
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

    def check_for_updates(manual=False):
        """Check GitHub for a newer release."""
        from PyQt6.QtWidgets import QMessageBox
        thread = UpdateCheckThread()

        def on_update(version, url, notes, asset_url):
            msg = QMessageBox(ov)
            msg.setWindowTitle("Update available")
            msg.setText("A new version {} is available.\nYou are running {}.".format(
                version.lstrip("v"), __version__))
            msg.setInformativeText("Do you want to download and install it now?")
            if notes:
                msg.setDetailedText(notes)
            buttons = QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Cancel
            if asset_url and sys.platform == "win32":
                buttons |= QMessageBox.StandardButton.Apply
            msg.setStandardButtons(buttons)
            msg.button(QMessageBox.StandardButton.Open).setText("Open download page")
            if asset_url and sys.platform == "win32":
                msg.button(QMessageBox.StandardButton.Apply).setText("Download and install")
            result = msg.exec()
            if result == QMessageBox.StandardButton.Open:
                open_release_page(url)
            elif result == QMessageBox.StandardButton.Apply and asset_url:
                _download_and_install(asset_url)

        def on_no_update():
            if manual:
                QMessageBox.information(ov, "Up to date",
                                        "You already have the latest version ({}).\n"
                                        "No update is needed.".format(__version__))

        def on_fail(err):
            if manual:
                QMessageBox.warning(ov, "Update check failed",
                                    "Could not check for updates.\n"
                                    "Please check your internet connection and try again.\n\n"
                                    + str(err))

        thread.update_available.connect(on_update)
        thread.no_update.connect(on_no_update)
        thread.check_failed.connect(on_fail)
        thread.start()
        # Keep reference to prevent garbage collection
        ov._update_thread = thread

    act_update = QAction("Check for updates")
    act_update.triggered.connect(lambda: check_for_updates(manual=True))
    act_settings.triggered.connect(open_settings)
    def _toggle_edit():
        ov.set_edit_mode(not ov.edit_mode)
        act_edit.setChecked(ov.edit_mode)
        _update_tray_tooltip()

    act_edit.triggered.connect(_toggle_edit)

    def _update_tray_tooltip():
        base = "Desktop Calendar"
        state = "Edit mode: on" if ov.edit_mode else "Edit mode: off (view only)"
        tray.setToolTip(base + "  -  " + state)

    ov.edit_mode_callback = lambda on: (
        act_edit.setChecked(bool(on)),
        _update_tray_tooltip())
    act_sync.triggered.connect(ov._sync_all)
    menu.addAction(act_update)
    menu.addAction(act_edit)
    menu.addAction(act_sync)
    menu.addAction(act_show)
    menu.addMenu(act_layout)
    menu.addMenu(act_view)
    menu.addMenu(act_font)
    menu.addAction(act_clock)
    menu.addAction(act_grad)
    menu.addAction(act_screen)
    menu.addAction(act_desktop)
    menu.addAction(act_startup)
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

    # Check for updates on startup (delayed, non-blocking)
    from PyQt6.QtCore import QTimer
    _startup_timer = QTimer()
    _startup_timer.setSingleShot(True)
    _startup_timer.timeout.connect(lambda: check_for_updates(manual=False))
    _startup_timer.start(5000)

    def show_whats_new():
        """One small box after an update, then remember the version."""
        from PyQt6.QtWidgets import QMessageBox
        current = load_config()
        last = current.get("last_run_version") or ""
        lines = notes_for(__version__)
        if last and last != __version__ and lines:
            QMessageBox.information(
                ov, "What is new in " + __version__,
                "Desktop Calendar updated from {} to {}.\n\n".format(last, __version__)
                + "\n".join("- " + line for line in lines))
        current["last_run_version"] = __version__
        save_config(current)

    QTimer.singleShot(2500, show_whats_new)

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


def _set_auto_text(ov, on):
    ov.cfg["auto_text"] = on
    if not on:
        ov.cfg.pop("_auto_ink", None)
    save_config(ov.cfg)
    if hasattr(ov, "_sample_ink"):
        ov._sample_ink()
    ov.update()


def _set_startup(ov, on):
    started = startup.set_enabled(on)
    ov.cfg["start_with_windows"] = bool(on) if started else startup.is_enabled()
    save_config(ov.cfg)


def _set_gradient(ov, on):
    ov.cfg["gradient_enabled"] = on
    if on and float(ov.cfg.get("opacity", 0) or 0) <= 0.01:
        # A panel with no strength would be invisible: give it some.
        ov.cfg["opacity"] = 0.72
    save_config(ov.cfg)
    ov.update()


def _download_and_install(asset_url):
    """Download a new exe and replace the current one on Windows."""
    import os, sys, tempfile, subprocess, urllib.request
    from PyQt6.QtWidgets import QMessageBox, QProgressDialog
    from PyQt6.QtCore import Qt

    if not getattr(sys, "frozen", False):
        QMessageBox.information(None, "Not supported",
                                "Auto-update only works in the packaged app.\n"
                                "Please update manually from GitHub.")
        return

    current_exe = sys.executable
    new_exe = os.path.join(tempfile.gettempdir(), "DesktopCalendar-Windows_new.exe")

    progress = QProgressDialog("Downloading update...", "Cancel", 0, 100)
    progress.setWindowTitle("Updating")
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setMinimumDuration(0)
    progress.setValue(0)

    def download():
        try:
            urllib.request.urlretrieve(asset_url, new_exe)
            progress.setValue(100)
            return True
        except Exception as exc:
            QMessageBox.warning(None, "Download failed", str(exc))
            return False

    if not download():
        return

    # Create updater batch script. It waits for the app to close, removes the
    # old version, moves the new one in place, then starts it.
    bat_path = os.path.join(tempfile.gettempdir(), "dc_update.bat")
    with open(bat_path, "w") as f:
        f.write("@echo off\n")
        f.write("timeout /t 3 /nobreak >nul\n")
        f.write(":retry\n")
        f.write('del /f /q "{}" >nul 2>&1\n'.format(current_exe))
        f.write('if exist "{}" (timeout /t 1 /nobreak >nul & goto retry)\n'.format(current_exe))
        f.write('move /y "{}" "{}" >nul\n'.format(new_exe, current_exe))
        # Remove any leftover temp files from older updates.
        f.write('del /f /q "{}" >nul 2>&1\n'.format(
            os.path.join(tempfile.gettempdir(), "DesktopCalendar-Windows_new.exe")))
        f.write('start "" "{}"\n'.format(current_exe))
        f.write('del "%~f0"\n')

    # Run the updater and quit
    subprocess.Popen(["cmd", "/c", bat_path], creationflags=0x00000008)  # DETACHED_PROCESS
    from PyQt6.QtWidgets import QApplication
    QApplication.quit()


if __name__ == "__main__":
    main()
