"""Put a PyQt window on the macOS desktop, behind desktop icons."""
import sys


def set_desktop_level(qwidget):
    """Best-effort: place window at desktop level. Requires PyObjC."""
    try:
        import Cocoa  # noqa
        from Cocoa import NSApp
    except Exception as e:
        print("PyObjC not available, window stays normal:", e)
        return False
    try:
        # Get the NSWindow backing the QWidget
        win_id = int(qwidget.winId())
        # Find matching NSWindow
        ns_window = None
        for w in NSApp.windows():
            if int(w.windowNumber()) == win_id or w.contentView().superview() is not None:
                # fallback: pick the newest window
                ns_window = w
        if ns_window is None and NSApp.windows():
            ns_window = NSApp.windows()[-1]
        if ns_window is None:
            return False
        # Desktop level: behind icons
        # kCGDesktopWindowLevel is 0? Use 0 (desktop) + 1 to be above wallpaper
        ns_window.setLevel_(0)  # desktop level
        # Collection behavior: show on all spaces, stationary
        ns_window.setCollectionBehavior_(1 << 0 | 1 << 4 | 1 << 5)  # canJoinAllSpaces | stationary | ignoresCycle
        ns_window.setCanBecomeKeyWindow_(False)
        ns_window.setCanBecomeMainWindow_(False)
        return True
    except Exception as e:
        print("mac desktop parenting failed:", e)
        return False
