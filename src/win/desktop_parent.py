"""Parent a PyQt window onto the Windows desktop wallpaper (WorkerW trick)."""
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

SMTO_NORMAL = 0x0000
HWND_TOP = 0
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080


def find_workerw():
    """Create/find the WorkerW window that sits behind desktop icons."""
    progman = FindWindow("Progman", None)
    if not progman:
        return None
    # Ask Progman to spawn a WorkerW.
    res = ctypes.c_ulong()
    SendMessageTimeout(progman, 0x052C, 0, 0, SMTO_NORMAL, 1000, ctypes.byref(res))
    # Find the WorkerW that has SHELLDLL_DefView as child.
    workerw = None
    def enum_cb(hwnd, _):
        nonlocal workerw
        defview = FindWindowEx(hwnd, None, "SHELLDLL_DefView", None)
        if defview:
            workerw = FindWindowEx(None, hwnd, "WorkerW", None)
        return True
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows(EnumWindowsProc(enum_cb), 0)
    return workerw


def parent_to_desktop(hwnd):
    workerw = find_workerw()
    if workerw:
        SetParent(hwnd, workerw)
        return True
    # fallback: parent to desktop window
    SetParent(hwnd, GetDesktopWindow())
    return False
