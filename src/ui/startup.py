"""Start the app when the user signs in to Windows.

The setting is one value under the current user's Run key. Nothing is written
when the user turns the option off.
"""
import os
import sys

try:
    import winreg
except ImportError:          # not on Windows
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "DesktopCalendar"


def is_available():
    """True when this system can add the app to start-up."""
    return sys.platform == "win32" and winreg is not None


def _command():
    """The command Windows should run at sign-in."""
    exe = sys.executable
    if getattr(sys, "frozen", False):
        # --background: open quietly, without update or "what is new" boxes.
        return '"%s" --background' % exe
    main_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "main.py")
    return '"%s" "%s"' % (exe, main_py)


def refresh():
    """Point an existing start-up entry at this copy of the app.

    After an update or a move, the old entry may name a file that is gone.
    """
    if not is_available() or not getattr(sys, "frozen", False):
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_NAME)
    except OSError:
        return
    target = str(value).strip()
    target = target[1:].split('"', 1)[0] if target.startswith('"') else target.split(" ", 1)[0]
    if not target or not os.path.exists(target):
        set_enabled(True)


def is_enabled():
    """True when the app is set to start at sign-in."""
    if not is_available():
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_NAME)
            return bool(value)
    except OSError:
        return False


def set_enabled(on):
    """Add or remove the start-up entry. True when it worked."""
    if not is_available():
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except OSError:
                    pass
        return True
    except OSError:
        return False
