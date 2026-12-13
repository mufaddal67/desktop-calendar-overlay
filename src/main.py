import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

QApplication.setHighDpiScaleFactorRoundingPolicy(
    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

from ui.overlay import Overlay
from ui.settings import SettingsWindow
from ui.tray import TrayController
from ui.update_checker import UpdateCheckThread, open_release_page
from ui.whats_new import notes_for, notes_since
from ui.register_app import ensure_registered
from config import load as load_config, save as save_config
from version import __version__


def _cleanup_old_files():
    """Remove leftover files from older versions and failed updates."""
    import tempfile, glob
    # Temp files left by the updater.
    for name in ("DesktopCalendar-Windows_new.exe", "dc_update.bat",
                 "DesktopCalendar-Setup_update.exe"):
        try:
            p = os.path.join(tempfile.gettempdir(), name)
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass
    # Old exe copies sitting next to the running one (e.g. a downloaded
    # older version that was never removed).
    try:
        from ui.register_app import is_installed
        if getattr(sys, "frozen", False) and not is_installed():
            folder = os.path.dirname(sys.executable)
            current = os.path.basename(sys.executable).lower()
            for p in glob.glob(os.path.join(folder, "DesktopCalendar*.exe")):
                name = os.path.basename(p).lower()
                # Keep this exe and any installer the user downloaded.
                if name == current or "setup" in name:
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
    # macOS / others: an OS file lock. It is released when the process ends,
    # even after a crash, so a stale lock (or a reused process id, which the
    # old pid file mistook for a running copy) can never stop the app opening.
    try:
        import fcntl
        lock_path = os.path.join(os.path.expanduser("~"), ".desktop_calendar.lock")
        fh = open(lock_path, "w")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        fh.write(str(os.getpid()))
        fh.flush()
        _ensure_single_instance._lock = fh
        return True
    except Exception:
        return True


def _run_quietly():
    """Windows: a background app should never compete with the user's work.

    Below-normal priority, and the start-up memory handed back to Windows
    once the calendar is drawn.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        kernel32 = ctypes.windll.kernel32
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(),
                                  BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass


def _trim_memory():
    if sys.platform != "win32":
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetProcessWorkingSetSize(kernel32.GetCurrentProcess(),
                                          ctypes.c_size_t(-1), ctypes.c_size_t(-1))
    except Exception:
        pass


def main():
    # Started by Windows at sign-in: no boxes, just the calendar.
    quiet = "--background" in sys.argv
    _run_quietly()
    _cleanup_old_files()
    if not _ensure_single_instance():
        return
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    from ui.overlay import load_bundled_fonts
    load_bundled_fonts()
    try:
        import os as _os, sys as _sys
        # Built app: next to the bundle. From source: the repo's assets.
        _base = getattr(_sys, "_MEIPASS",
                        _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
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
    try:
        from ui.startup import refresh as _refresh_startup
        _refresh_startup()
    except Exception:
        pass
    # Colours that oppose the wallpaper are picked live by the calendar
    # itself (see ui/wallpaper.py), so nothing to set up here.
    ov = Overlay(desktop_mode=True)
    tray = None
    settings_win = None

    def open_settings():
        """One Settings window: bring it back if it is already open."""
        nonlocal settings_win
        if settings_win is not None:
            try:
                if settings_win.isVisible():
                    settings_win.showNormal()
                    settings_win.raise_()
                    settings_win.activateWindow()
                    return
            except RuntimeError:
                pass
        cfg_now = dict(ov.cfg)
        win = SettingsWindow({k: v for k, v in cfg_now.items()
                              if not str(k).startswith("_")},
                             on_apply=tray.settings_applied,
                             on_sync=ov._sync_all, live=ov)
        win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        settings_win = win
        tray.settings_window = win
        win.show()
        win.raise_()
        win.activateWindow()

    def check_for_updates(manual=False):
        """Check GitHub for a newer release."""
        from PyQt6.QtWidgets import QMessageBox
        thread = UpdateCheckThread()

        def on_update(version, url, notes, asset_url):
            if not manual:
                # No box at start-up: a quiet notice from the tray instead.
                tray.notify("Update available",
                            "Version {} is ready. Click here to install it."
                            .format(version.lstrip("v")),
                            lambda: on_update_dialog(version, url, notes, asset_url))
                return
            on_update_dialog(version, url, notes, asset_url)

        def on_update_dialog(version, url, notes, asset_url):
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

    tray = TrayController(app, ov, open_settings, check_for_updates)

    if cfg.get("layout") == "tray":
        ov.hide()

    # Check for updates on startup (delayed, non-blocking)
    from PyQt6.QtCore import QTimer
    _startup_timer = QTimer()
    _startup_timer.setSingleShot(True)
    _startup_timer.timeout.connect(lambda: check_for_updates(manual=False))
    # Later after a sign-in, when the computer is busy starting everything.
    _startup_timer.start(90000 if quiet else 8000)

    def show_whats_new():
        """One small box after an update, then remember the version."""
        from PyQt6.QtWidgets import QMessageBox
        # The calendar's own settings are the live copy: update those, so a
        # later save from the tray does not bring the old version back.
        current = ov.cfg
        last = current.get("last_run_version") or ""
        lines = notes_since(last, __version__) if last else notes_for(__version__)
        if last and last != __version__ and lines:
            text = ("Desktop Calendar updated from {} to {}.\n\n".format(last, __version__)
                    + "\n".join("- " + line for line in lines))
            # A tray notice; the full list opens only if it is clicked.
            tray.notify("Updated to " + __version__, lines[0],
                        lambda: QMessageBox.information(
                            ov, "What is new in " + __version__, text))
        current["last_run_version"] = __version__
        save_config(current)

    QTimer.singleShot(2500, show_whats_new)
    QTimer.singleShot(15000, _trim_memory)

    sys.exit(app.exec())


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

    from ui.register_app import is_installed
    installed = is_installed() or "setup" in asset_url.lower()
    current_exe = sys.executable
    new_exe = os.path.join(tempfile.gettempdir(),
                           "DesktopCalendar-Setup_update.exe" if installed
                           else "DesktopCalendar-Windows_new.exe")

    progress = QProgressDialog("Downloading update...", "Cancel", 0, 100)
    progress.setWindowTitle("Updating")
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setMinimumDuration(0)
    progress.setValue(0)

    def download():
        from net import download as fetch
        from PyQt6.QtWidgets import QApplication

        def step(done, total):
            if total:
                progress.setValue(min(99, int(done * 100 / total)))
            QApplication.processEvents()

        try:
            if not fetch(asset_url, new_exe, progress=step,
                         cancelled=progress.wasCanceled):
                progress.close()
                return False
            progress.setValue(100)
            return True
        except Exception as exc:
            progress.close()
            # Some antivirus or network setups block the download inside the
            # app. The browser gets through, so offer that instead.
            from ui.update_checker import open_release_page
            box = QMessageBox(QMessageBox.Icon.Warning, "Download failed",
                              "The update could not be downloaded inside the app.\n\n"
                              "Open the download page in your browser instead? "
                              "Run DesktopCalendar-Setup.exe from there.")
            box.setDetailedText(str(exc))
            box.setStandardButtons(QMessageBox.StandardButton.Open
                                   | QMessageBox.StandardButton.Cancel)
            box.button(QMessageBox.StandardButton.Open).setText("Open download page")
            if box.exec() == QMessageBox.StandardButton.Open:
                open_release_page(None)
            return False

    if not download():
        return

    bat_path = os.path.join(tempfile.gettempdir(), "dc_update.bat")
    if installed:
        # Installed app: run the new installer silently once this copy has
        # closed. It replaces the files and opens the app again.
        with open(bat_path, "w") as f:
            f.write("@echo off\n")
            f.write("ping -n 4 127.0.0.1 >nul\n")
            f.write('"{}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS\n'
                    .format(new_exe))
            f.write('del /f /q "{}" >nul 2>&1\n'.format(new_exe))
            f.write('del "%~f0"\n')
        subprocess.Popen(["cmd", "/c", bat_path], creationflags=0x08000000)  # no window
        from PyQt6.QtWidgets import QApplication
        QApplication.quit()
        return

    # Portable exe: a batch script waits for the app to close, removes the
    # old version, moves the new one in place, then starts it.
    with open(bat_path, "w") as f:
        f.write("@echo off\n")
        f.write("ping -n 4 127.0.0.1 >nul\n")
        f.write(":retry\n")
        f.write('del /f /q "{}" >nul 2>&1\n'.format(current_exe))
        f.write('if exist "{}" (ping -n 2 127.0.0.1 >nul & goto retry)\n'.format(current_exe))
        f.write('move /y "{}" "{}" >nul\n'.format(new_exe, current_exe))
        # Remove any leftover temp files from older updates.
        f.write('del /f /q "{}" >nul 2>&1\n'.format(
            os.path.join(tempfile.gettempdir(), "DesktopCalendar-Windows_new.exe")))
        f.write('start "" "{}"\n'.format(current_exe))
        f.write('del "%~f0"\n')

    # Run the updater and quit
    subprocess.Popen(["cmd", "/c", bat_path], creationflags=0x08000000)  # no window
    from PyQt6.QtWidgets import QApplication
    QApplication.quit()


if __name__ == "__main__":
    main()
