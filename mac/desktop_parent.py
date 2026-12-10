"""Put a PyQt window on the macOS desktop, behind desktop icons."""
import sys


def set_desktop_level(qwidget):
    """Best-effort: place window at desktop level. Requires PyObjC."""
    try:
        import Cocoa  # noqa
    except Exception as e:
        print("PyObjC not available, window stays normal:", e)
        return False
    ns_window = None
    try:
        import objc
        from Cocoa import NSView
        view = objc.objc_object(c_void_p=int(qwidget.winId()))
        ns_window = getattr(view, "window", lambda: None)()
        if ns_window is None and hasattr(view, "window"):
            ns_window = view.window()
    except Exception as e:
        print("mac desktop parenting: view lookup failed:", e)
    if ns_window is None:
        try:
            from Cocoa import NSApp
            if NSApp.windows():
                ns_window = NSApp.windows()[-1]
        except Exception:
            pass
    if ns_window is None:
        return False
    try:
        # Desktop level: 0 is the desktop; keep just above the wallpaper.
        ns_window.setLevel_(0)
        # canJoinAllSpaces | stationary | ignoresCycle
        ns_window.setCollectionBehavior_(1 << 0 | 1 << 4 | 1 << 5)
        ns_window.setCanBecomeKeyWindow_(False)
        ns_window.setCanBecomeMainWindow_(False)
        return True
    except Exception as e:
        print("mac desktop parenting failed:", e)
        return False
