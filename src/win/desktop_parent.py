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


# Windows 11 24H2 and later "raise" the desktop: the icons (SHELLDLL_DefView)
# stay inside Progman and the wallpaper is a WorkerW *child* of Progman. A
# window there must be a child of Progman, stacked just under the icons and
# above that wallpaper child, or it is drawn under the wallpaper (invisible).
_raised = False
_icons_view = None

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
LWA_ALPHA = 0x2
SWP_NOZORDER = 0x0004


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(POINT)]
user32.ClientToScreen.restype = wintypes.BOOL
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD,
                                              ctypes.c_ubyte, wintypes.DWORD]
user32.SetLayeredWindowAttributes.restype = wintypes.BOOL


def _hv(h):
    """A window handle as a plain int (0 for none), whatever ctypes gave."""
    if h is None:
        return 0
    v = getattr(h, "value", h)
    return int(v or 0)


def find_workerw(refresh=False):
    """Return the window that holds the wallpaper layer behind the icons."""
    global _worker_cache, _raised, _icons_view
    if not refresh and _worker_cache and IsWindow(_worker_cache):
        if not _raised or (_icons_view and IsWindow(_icons_view)):
            return _worker_cache
    progman = FindWindow("Progman", None)
    if not progman:
        return None
    # Ask the shell to spawn a WorkerW behind the icons (once).
    res = ctypes.c_size_t()
    for wparam, lparam in ((0x0D, 0), (0x0D, 1)):
        SendMessageTimeout(progman, 0x052C, wparam, lparam, SMTO_NORMAL,
                           1000, ctypes.byref(res))

    # 24H2+: icons still in Progman, and a wallpaper WorkerW inside it too.
    view = FindWindowEx(progman, None, "SHELLDLL_DefView", None)
    if view and FindWindowEx(progman, None, "WorkerW", None):
        _raised = True
        _icons_view = wintypes.HWND(view)
        _worker_cache = wintypes.HWND(progman)
        return _worker_cache
    _raised = False
    _icons_view = None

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
    return _hv(GetParent(wintypes.HWND(hwnd))) == _hv(workerw)


def _screen_rect(h):
    r = RECT()
    if user32.GetWindowRect(h, ctypes.byref(r)):
        return r
    return None


def _client_origin(parent):
    """Where the parent's (0, 0) is on screen. Not (0, 0) when a monitor
    sits left of or above the main one: the desktop spans every monitor."""
    pt = POINT(0, 0)
    if parent and user32.ClientToScreen(parent, ctypes.byref(pt)):
        return pt.x, pt.y
    return 0, 0


def _keep_screen_place(h, rect, parent):
    """After SetParent the old numbers count from the new parent's corner.
    Move the window back to where it was on screen."""
    if rect is None:
        return
    ox, oy = _client_origin(parent)
    if ox or oy:
        SetWindowPos(h, None, rect.left - ox, rect.top - oy, 0, 0,
                     SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


def _ensure_layered(h):
    """A child of Progman is only drawn when it is a layered window."""
    ex = GetWindowLongPtr(h, GWL_EXSTYLE)
    if not ex & WS_EX_LAYERED:
        SetWindowLongPtr(h, GWL_EXSTYLE, ex | WS_EX_LAYERED)
        user32.SetLayeredWindowAttributes(h, 0, 255, LWA_ALPHA)


user32.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p,
                                ctypes.c_uint]
user32.RedrawWindow.restype = wintypes.BOOL
RDW_INVALIDATE = 0x0001
RDW_ERASE = 0x0004
RDW_ALLCHILDREN = 0x0080
RDW_UPDATENOW = 0x0100
RDW_FRAME = 0x0400


def _repaint(h):
    """Make Windows ask the window to draw itself again.

    Moving a window onto or off the wallpaper layer sends it no paint message,
    so Qt keeps treating it as hidden and stops drawing. The layer then shows
    an empty surface: the calendar vanished when edit mode was turned off.
    """
    try:
        user32.RedrawWindow(h, None, None, RDW_INVALIDATE | RDW_ERASE
                            | RDW_ALLCHILDREN | RDW_UPDATENOW | RDW_FRAME)
    except Exception:
        pass


def _wallpaper_slot():
    """Where to stack a window inside the desktop layer."""
    if _raised and _icons_view and IsWindow(_icons_view):
        return _icons_view            # just under the icons, over the wallpaper
    return wintypes.HWND(HWND_BOTTOM)


def parent_to_desktop(hwnd):
    """Parent the window to the desktop layer. True when fully on the desktop."""
    workerw = find_workerw()
    if workerw and not _raised:
        # Windows 10 / 11 before 24H2: the wallpaper WorkerW is a window of
        # Explorer, and Qt cannot draw a see-through window inside it
        # (UpdateLayeredWindowIndirect fails with "The parameter is
        # incorrect"), so the calendar was invisible there. Stay a normal
        # window at the very bottom instead; view-only lets clicks through.
        keep_at_bottom(hwnd)
        return False
    if workerw:
        h = wintypes.HWND(hwnd)
        if _hv(GetParent(h)) != _hv(workerw):
            rect = _screen_rect(h)
            # A popup window only becomes a real child when WS_CHILD is set.
            style = GetWindowLongPtr(h, GWL_STYLE)
            SetWindowLongPtr(h, GWL_STYLE,
                             (style & ~WS_POPUP) | WS_CHILD | WS_VISIBLE)
            if _raised:
                _ensure_layered(h)
            SetParent(h, workerw)
            _keep_screen_place(h, rect, workerw)
            moved = True
        else:
            moved = False
        SetWindowPos(h, _wallpaper_slot(), 0, 0, 0, 0,
                     SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
        if moved:
            _repaint(h)
        return True
    # Fallback: the window still floats, keep it at the very bottom.
    keep_at_bottom(hwnd)
    return False


def keep_on_wallpaper(hwnd):
    """Already on the desktop layer: make sure it is still stacked right.

    Explorer can rebuild its wallpaper window above ours (after a wallpaper
    change or a slideshow step), which would hide the calendar.
    """
    if not hwnd or not _raised:
        return
    try:
        if not is_on_desktop(hwnd):
            return
        SetWindowPos(wintypes.HWND(hwnd), _wallpaper_slot(), 0, 0, 0, 0,
                     SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:
        pass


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
    rect = _screen_rect(h)
    parent = GetParent(h)
    moved = _client_origin(parent) != (0, 0)
    SetParent(h, None)
    style = GetWindowLongPtr(h, GWL_STYLE)
    SetWindowLongPtr(h, GWL_STYLE, (style & ~WS_CHILD) | WS_POPUP | WS_VISIBLE)
    if moved and rect is not None:
        # Back to screen numbers: keep it where it was.
        SetWindowPos(h, None, rect.left, rect.top, 0, 0,
                     SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
    _repaint(h)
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


def _already_at_bottom(hwnd):
    """True when only hidden windows sit between this one and the desktop,
    so moving it again would change nothing (and wake Explorer and Qt)."""
    order = []

    def enum_cb(h, _):
        order.append(int(h or 0))
        return True

    try:
        user32.EnumWindows(EnumWindowsProc(enum_cb), 0)   # top to bottom
    except Exception:
        return False
    own = int(hwnd)
    if own not in order:
        return False
    for h in order[order.index(own) + 1:]:
        if not IsWindowVisible(wintypes.HWND(h)):
            continue
        return _desktop_class_name(h) in ("progman", "workerw")
    return False


def keep_at_bottom(hwnd):
    """Put the window behind every app but still above the desktop."""
    if not hwnd:
        return
    try:
        try:
            if _already_at_bottom(hwnd):
                return
        except Exception:
            pass   # never let the shortcut stop the real move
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
