"""Keep a PyQt window on the Windows desktop layer (behind other apps)."""
import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

FindWindow = user32.FindWindowW
FindWindowEx = user32.FindWindowExW
SendMessageTimeout = user32.SendMessageTimeoutW
SetParent = user32.SetParent
SetWindowPos = user32.SetWindowPos
GetDesktopWindow = user32.GetDesktopWindow
GetForegroundWindow = user32.GetForegroundWindow
GetClassNameW = user32.GetClassNameW
GetParent = user32.GetParent
IsWindow = user32.IsWindow

SMTO_NORMAL = 0x0000
HWND_BOTTOM = 1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                     wintypes.LPARAM)

# 64-bit safe signatures: without these the handles get truncated.
FindWindow.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
FindWindow.restype = wintypes.HWND
FindWindowEx.argtypes = [wintypes.HWND, wintypes.HWND,
                         wintypes.LPCWSTR, wintypes.LPCWSTR]
FindWindowEx.restype = wintypes.HWND
SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
SetParent.restype = wintypes.HWND
SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                         ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         ctypes.c_uint]
SetWindowPos.restype = wintypes.BOOL
GWL_STYLE = -16
WS_CHILD = 0x40000000
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
GetWindowLongPtr = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
SetWindowLongPtr = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
GetWindowLongPtr.restype = ctypes.c_ssize_t
SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
SetWindowLongPtr.restype = ctypes.c_ssize_t
SendMessageTimeout.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                               wintypes.LPARAM, wintypes.UINT, wintypes.UINT,
                               ctypes.POINTER(ctypes.c_size_t)]
SendMessageTimeout.restype = wintypes.LPARAM
GetForegroundWindow.restype = wintypes.HWND
GetParent.argtypes = [wintypes.HWND]
GetParent.restype = wintypes.HWND
IsWindow.argtypes = [wintypes.HWND]
IsWindow.restype = wintypes.BOOL
GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
GetClassNameW.restype = ctypes.c_int
user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]

DESKTOP_CLASSES = ("progman", "workerw", "shell_traywnd")

# Keep the WorkerW we already use. Asking the shell again spawns more of them,
# and a window moved into a new one can end up behind the wallpaper (invisible).
_worker_cache = None


def find_workerw(refresh=False):
    """Return the WorkerW window that sits behind the desktop icons."""
    global _worker_cache
    if not refresh and _worker_cache and IsWindow(_worker_cache):
        return _worker_cache
    progman = FindWindow("Progman", None)
    if not progman:
        return None
    # Ask the shell to spawn a WorkerW behind the icons (once).
    res = ctypes.c_size_t()
    for wparam, lparam in ((0x0D, 0), (0x0D, 1)):
        SendMessageTimeout(progman, 0x052C, wparam, lparam, SMTO_NORMAL,
                           1000, ctypes.byref(res))

    holder = []      # WorkerW that holds SHELLDLL_DefView (icons)
    target = []      # WorkerW right after it: this one is behind the icons

    def enum_cb(hwnd, _):
        if FindWindowEx(hwnd, None, "SHELLDLL_DefView", None):
            holder.append(hwnd)
            nxt = FindWindowEx(None, hwnd, "WorkerW", None)
            if nxt:
                target.append(nxt)
        return True

    user32.EnumWindows(EnumWindowsProc(enum_cb), 0)
    if target:
        _worker_cache = wintypes.HWND(target[0])
    elif holder:
        _worker_cache = wintypes.HWND(holder[0])
    else:
        _worker_cache = None
    return _worker_cache


def is_on_desktop(hwnd):
    """True when the window is already a child of the desktop layer."""
    if not hwnd:
        return False
    workerw = find_workerw()
    if not workerw:
        return False
    return GetParent(wintypes.HWND(hwnd)) == workerw


def parent_to_desktop(hwnd):
    """Parent the window to the desktop layer. True when fully on the desktop."""
    workerw = find_workerw()
    if workerw:
        h = wintypes.HWND(hwnd)
        if GetParent(h) != workerw:
            # A popup window only becomes a real child when WS_CHILD is set.
            style = GetWindowLongPtr(h, GWL_STYLE)
            SetWindowLongPtr(h, GWL_STYLE,
                             (style & ~WS_POPUP) | WS_CHILD | WS_VISIBLE)
            SetParent(h, workerw)
        SetWindowPos(h, HWND_BOTTOM, 0, 0, 0, 0,
                     SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
        return True
    # Fallback: the window still floats, keep it at the very bottom.
    keep_at_bottom(hwnd)
    return False


def _desktop_class_name(hwnd):
    """Class name of a window in lower case, or '' for a null handle."""
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    GetClassNameW(wintypes.HWND(hwnd), buf, 256)
    return buf.value.lower()


def is_on_desktop_layer(hwnd):
    """True when any window of the desktop layer holds this one.

    The shell has many WorkerW windows, so compare the class name instead of
    one cached handle: a window trapped in any of them cannot be moved or
    clicked, and it sits behind the wallpaper.
    """
    if not hwnd:
        return False
    seen = set()
    cur = GetParent(wintypes.HWND(hwnd))
    while cur and int(cur) not in seen and len(seen) < 8:
        seen.add(int(cur))
        if _desktop_class_name(cur) in ("progman", "workerw"):
            return True
        cur = GetParent(cur)
    return False


def detach_from_desktop(hwnd):
    """Take the window off the desktop layer, so it can be a normal window."""
    if not hwnd:
        return False
    h = wintypes.HWND(hwnd)
    if not is_on_desktop_layer(hwnd):
        return False
    SetParent(h, None)
    style = GetWindowLongPtr(h, GWL_STYLE)
    SetWindowLongPtr(h, GWL_STYLE, (style & ~WS_CHILD) | WS_POPUP | WS_VISIBLE)
    return True


IsWindowVisible = user32.IsWindowVisible
IsWindowVisible.argtypes = [wintypes.HWND]
IsWindowVisible.restype = wintypes.BOOL


def desktop_slot(own=None):
    """The z-order handle that puts a window just above the desktop.

    HWND_BOTTOM is not safe: once the shell has split the desktop into
    WorkerW windows (it does when anything asks for the wallpaper layer), the
    very bottom is *under* the wallpaper, and a window there is invisible.
    Instead go right under the window that sits just above the highest
    visible desktop window. Returns HWND_BOTTOM only if nothing is found.
    """
    order = []

    def enum_cb(hwnd, _):
        order.append(hwnd)
        return True

    try:
        user32.EnumWindows(EnumWindowsProc(enum_cb), 0)   # top to bottom
    except Exception:
        return HWND_BOTTOM
    own = int(own) if own else 0
    prev = None
    for hwnd in order:
        if int(hwnd or 0) == own:
            continue
        if (_desktop_class_name(hwnd) in ("progman", "workerw")
                and IsWindowVisible(wintypes.HWND(hwnd))):
            return prev if prev else HWND_BOTTOM
        prev = hwnd
    return HWND_BOTTOM


def keep_at_bottom(hwnd):
    """Put the window behind every app but still above the desktop."""
    if not hwnd:
        return
    try:
        slot = desktop_slot(hwnd)
        SetWindowPos(wintypes.HWND(hwnd),
                     wintypes.HWND(slot) if slot != HWND_BOTTOM else HWND_BOTTOM,
                     0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:
        pass


def icon_host():
    """The top-level window that draws the desktop icons, or None."""
    progman = FindWindow("Progman", None)
    if progman and FindWindowEx(progman, None, "SHELLDLL_DefView", None):
        return wintypes.HWND(progman)
    holder = []

    def enum_cb(hwnd, _):
        if FindWindowEx(hwnd, None, "SHELLDLL_DefView", None):
            holder.append(hwnd)
            return False
        return True

    try:
        user32.EnumWindows(EnumWindowsProc(enum_cb), 0)
    except Exception:
        return None
    return wintypes.HWND(holder[0]) if holder else None


def keep_below_icons(hwnd):
    """Put the window just under the desktop icons, so the icons stay in front.

    The window stays a normal window, so clicks still reach it; only the
    stacking order changes. It still covers the wallpaper.
    """
    if not hwnd:
        return False
    host = icon_host()
    if not host:
        return False
    try:
        return bool(SetWindowPos(wintypes.HWND(hwnd), host, 0, 0, 0, 0,
                                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))
    except Exception:
        return False


def desktop_is_foreground():
    """True when the desktop itself (or an empty shell area) is in front."""
    try:
        hwnd = GetForegroundWindow()
        if not hwnd:
            return True
        buf = ctypes.create_unicode_buffer(256)
        GetClassNameW(hwnd, buf, 256)
        return hwnd == 0 or buf.value.lower() in DESKTOP_CLASSES
    except Exception:
        return True
