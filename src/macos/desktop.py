"""macOS: keep the calendar on the desktop, behind every app.

Qt has no "stay on the desktop" option on macOS, so the window's level is
set through PyObjC:

- desktop level: just above the desktop icons and below every normal window,
  so it never covers an app but still takes clicks (the Finder's icon layer
  would swallow clicks if it sat under the icons);
- on every Space, not moved by Mission Control, left out of Cmd+Tab.

The Tray-only pop-up uses the normal level so it opens over apps. Edit mode
stays on the desktop: it only takes clicks where the calendar is visible. Every call is best-effort: without PyObjC nothing breaks,
the calendar is just a normal window.
"""
import sys

# NSWindowCollectionBehavior flags
_ALL_SPACES = 1 << 0
_STATIONARY = 1 << 4
_IGNORES_CYCLE = 1 << 6

_ns_cache = {}


def _ns_window(qwidget):
    try:
        import objc
        wid = int(qwidget.winId())
        if wid in _ns_cache:
            return _ns_cache[wid]
        view = objc.objc_object(c_void_p=wid)
        win = view.window()
        if win is not None:
            _ns_cache[wid] = win
        return win
    except Exception:
        return None


def _desktop_level():
    try:
        from Quartz import CGWindowLevelForKey, kCGDesktopIconWindowLevelKey
        return int(CGWindowLevelForKey(kCGDesktopIconWindowLevelKey)) + 1
    except Exception:
        # kCGDesktopIconWindowLevel is kCGMinimumWindowLevel + 20
        return -2147483603 + 1


def set_level(qwidget, on_desktop):
    """Put the window on the desktop (True) or at the normal level (False)."""
    if sys.platform != "darwin":
        return False
    win = _ns_window(qwidget)
    if win is None:
        return False
    try:
        if on_desktop:
            win.setLevel_(_desktop_level())
            win.setCollectionBehavior_(_ALL_SPACES | _STATIONARY | _IGNORES_CYCLE)
        else:
            win.setLevel_(0)          # NSNormalWindowLevel
            win.setCollectionBehavior_(_ALL_SPACES)
        win.setHidesOnDeactivate_(False)
        return True
    except Exception as e:
        print("mac desktop level failed:", e)
        return False


def set_click_through(qwidget, on):
    """Let clicks pass through the window to whatever is behind it."""
    if sys.platform != "darwin":
        return False
    win = _ns_window(qwidget)
    if win is None:
        return False
    try:
        win.setIgnoresMouseEvents_(bool(on))
        return True
    except Exception:
        return False


def activate_app():
    """Bring this app to the front so its window gets the keyboard (Esc)."""
    try:
        from AppKit import NSApp, NSApplication
        app = NSApp() if callable(NSApp) else NSApp
        if app is None:
            app = NSApplication.sharedApplication()
        app.activateIgnoringOtherApps_(True)
    except Exception:
        pass
