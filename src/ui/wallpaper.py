"""Read the wallpaper behind the widget to pick a readable text colour and a
contrasting accent colour.

Light text on a dark wallpaper, dark text on a light one. The manual text
colour and accent stay in charge when the user turns the automatic pick off.
"""
import os
import sys
import colorsys

from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

DARK_INK = "#1c1a17"
LIGHT_INK = "#f4efe4"

# Mean brightness under this value counts as a dark wallpaper.
DARK_BELOW = 118


def _brightness(rgb):
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _median_brightness(colors):
    if not colors:
        return None
    vals = sorted(_brightness(c) for c in colors)
    return vals[len(vals) // 2]


def _windows_wallpaper():
    if sys.platform != "win32":
        return "", "fill"
    path = ""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.user32.SystemParametersInfoW(0x0073, 1024, buf, 0):
            path = buf.value or ""
    except Exception:
        path = ""

    style = "fill"
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Control Panel\Desktop") as key:
            value, _ = winreg.QueryValueEx(key, "WallpaperStyle")
            tiled, _ = winreg.QueryValueEx(key, "TileWallpaper")
        value, tiled = str(value), str(tiled)
        if tiled == "1":
            style = "tile"
        elif value == "0":
            style = "center"
        elif value == "2":
            style = "stretch"
        elif value == "6":
            style = "fit"
        elif value == "22":
            style = "span"
        else:
            style = "fill"
    except Exception:
        pass
    return path, style


def _mac_wallpaper():
    if sys.platform != "darwin":
        return ""
    try:
        import Cocoa
        from Cocoa import NSScreen, NSWorkspace
        ws = NSWorkspace.sharedWorkspace()
        for screen in NSScreen.screens():
            url = ws.desktopImageURLForScreen_(screen)
            if url is None:
                continue
            path = url.path()
            if path and os.path.exists(path):
                return path
    except Exception:
        pass
    return ""


def _wallpaper_path():
    if sys.platform == "win32":
        path, _ = _windows_wallpaper()
        return path, _windows_wallpaper()[1] if False else None
    if sys.platform == "darwin":
        return _mac_wallpaper(), "fill"
    return "", "fill"


def _virtual_rect():
    rects = [s.geometry() for s in QApplication.screens()]
    if not rects:
        return None
    left = min(r.left() for r in rects)
    top = min(r.top() for r in rects)
    right = max(r.right() for r in rects)
    bottom = max(r.bottom() for r in rects)
    from PyQt6.QtCore import QRect
    return QRect(left, top, right - left + 1, bottom - top + 1)


def _image_points(img_w, img_h, scr, rect, style, cols=11, rows=9):
    sx, sy, sw, sh = scr.x(), scr.y(), scr.width(), scr.height()
    if sw <= 0 or sh <= 0:
        return []
    pts = []
    for j in range(rows):
        for i in range(cols):
            px = rect.x() - sx + (i + 0.5) * rect.width() / cols
            py = rect.y() - sy + (j + 0.5) * rect.height() / rows
            if style == "stretch":
                ix, iy = px * img_w / sw, py * img_h / sh
            elif style == "tile":
                ix, iy = px % img_w, py % img_h
            elif style == "center":
                ix = px - (sw - img_w) / 2.0
                iy = py - (sh - img_h) / 2.0
            else:
                scale = (max(sw / img_w, sh / img_h) if style == "fill"
                         else min(sw / img_w, sh / img_h))
                ix = (px - (sw - img_w * scale) / 2.0) / scale
                iy = (py - (sh - img_h * scale) / 2.0) / scale
            if 0 <= ix < img_w and 0 <= iy < img_h:
                pts.append((int(ix), int(iy)))
    return pts


def _wallpaper_style():
    if sys.platform == "win32":
        _, style = _windows_wallpaper()
        return style
    return "fill"


def _sample_wallpaper_colors(rect, screen):
    """Samples straight from the wallpaper file, with no window on top."""
    if sys.platform == "win32":
        path, style = _windows_wallpaper()
    elif sys.platform == "darwin":
        path = _mac_wallpaper()
        style = "fill"
    else:
        return []
    if not path or not os.path.exists(path):
        return []
    img = QImage(path)
    if img.isNull():
        return []
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    scr = screen.geometry()
    if style == "span":
        scr = _virtual_rect() or scr
        style = "fill"
    points = _image_points(img.width(), img.height(), scr, rect, style)
    colors = []
    for x, y in points:
        c = img.pixelColor(x, y)
        colors.append((c.red(), c.green(), c.blue()))
    return colors


def _screen_colors(screen, rect):
    """Fallback: copy the screen area and read its pixels.

    Only used on Windows. On macOS this triggers a screen-recording
    permission prompt, so it is avoided.
    """
    if sys.platform != "win32":
        return []
    geo = screen.geometry()
    shot = screen.grabWindow(0, rect.x() - geo.x(), rect.y() - geo.y(),
                             rect.width(), rect.height())
    if shot.isNull():
        return []
    img = shot.toImage()
    if img.isNull():
        return []
    step = 9
    colors = []
    for y in range(0, img.height(), step):
        for x in range(0, img.width(), step):
            c = img.pixelColor(x, y)
            colors.append((c.red(), c.green(), c.blue()))
    return colors


def _sample_colors(rect, screen):
    colors = []
    try:
        colors = _sample_wallpaper_colors(rect, screen)
    except Exception:
        colors = []
    if not colors and sys.platform == "win32":
        try:
            colors = _screen_colors(screen, rect)
        except Exception:
            colors = []
    return colors


def auto_ink(rect, screen=None):
    if screen is None:
        app = QApplication.instance()
        screen = app.primaryScreen() if app is not None else None
    if screen is None or rect.width() <= 0 or rect.height() <= 0:
        return None
    colors = _sample_colors(rect, screen)
    bright = _median_brightness(colors)
    if bright is None:
        return None
    return LIGHT_INK if bright < DARK_BELOW else DARK_INK


def auto_accent(rect, screen=None):
    """Pick an accent colour that opposes the wallpaper's average colour."""
    if screen is None:
        app = QApplication.instance()
        screen = app.primaryScreen() if app is not None else None
    if screen is None or rect.width() <= 0 or rect.height() <= 0:
        return None
    colors = _sample_colors(rect, screen)
    if not colors:
        return None
    r = sum(c[0] for c in colors) / len(colors)
    g = sum(c[1] for c in colors) / len(colors)
    b = sum(c[2] for c in colors) / len(colors)
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    # Oppose the wallpaper hue.
    h = (h + 0.5) % 1.0
    # Keep it vivid and readable.
    s = max(0.55, min(0.85, s if s > 0.2 else 0.65))
    v = 0.78 if v < 0.5 else 0.62
    rr, gg, bb = colorsys.hsv_to_rgb(h, s, v)
    return "#%02x%02x%02x" % (int(rr * 255), int(gg * 255), int(bb * 255))
