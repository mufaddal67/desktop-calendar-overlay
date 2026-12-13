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

DARK_INK = "#14161b"
LIGHT_INK = "#f5f7fb"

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


def wallpaper_image():
    """The desktop wallpaper as a QImage and its fit style, or (None, "")."""
    if sys.platform == "win32":
        path, style = _windows_wallpaper()
    elif sys.platform == "darwin":
        path, style = _mac_wallpaper(), "fill"
    else:
        return None, ""
    if not path or not os.path.exists(path):
        return None, ""
    img = QImage(path)
    if img.isNull() and sys.platform == "darwin":
        img = _mac_image(path)
    if img is None or img.isNull():
        return None, ""
    return img.convertToFormat(QImage.Format.Format_RGB32), style


_MAC_CACHE = {}


def _mac_image(path):
    """macOS: read a wallpaper Qt cannot open (HEIC dynamic wallpapers).

    The built-in macOS wallpapers are .heic files, which many Qt builds
    cannot read. AppKit can: it is turned into PNG bytes for Qt. Returns a
    QImage, null when it does not work.
    """
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        key = (path, 0)
    if key in _MAC_CACHE:
        return _MAC_CACHE[key]
    _MAC_CACHE.clear()
    _MAC_CACHE[key] = img = _mac_image_read(path)
    return img


def _mac_image_read(path):
    try:
        from AppKit import NSBitmapImageRep, NSImage
        ns = NSImage.alloc().initWithContentsOfFile_(path)
        if ns is None:
            return QImage()
        tiff = ns.TIFFRepresentation()
        rep = NSBitmapImageRep.imageRepWithData_(tiff) if tiff is not None else None
        if rep is None:
            return QImage()
        png = rep.representationUsingType_properties_(4, None)  # PNG
        if png is None:
            return QImage()
        return QImage.fromData(bytes(png))
    except Exception:
        return QImage()


def solid_background():
    """Windows: the plain desktop colour, when there is no picture."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Control Panel\Colors") as key:
            value, _ = winreg.QueryValueEx(key, "Background")
        r, g, b = (int(x) for x in str(value).split()[:3])
        return (r, g, b)
    except Exception:
        return None


def colors_from_image(img, style, scr, rect):
    """Pixel colours of the wallpaper image under one screen rectangle."""
    if img is None or img.isNull():
        return []
    if style == "span":
        scr = _virtual_rect() or scr
        style = "fill"
    points = _image_points(img.width(), img.height(), scr, rect, style)
    colors = []
    for x, y in points:
        c = img.pixelColor(x, y)
        colors.append((c.red(), c.green(), c.blue()))
    return colors


def _sample_wallpaper_colors(rect, screen):
    """Samples straight from the wallpaper file, with no window on top."""
    img, style = wallpaper_image()
    if img is None:
        solid = solid_background()
        return [solid] if solid else []
    return colors_from_image(img, style, screen.geometry(), rect)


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


def palette_from_colors(colors):
    """Colours that stand out against a patch of wallpaper.

    Returns a dict:
      dark    - True when the wallpaper is dark
      ink     - text colour: light on dark wallpaper, dark on light
      accent  - the wallpaper's opposite hue, bright on dark and deep on light;
                used for today, the date line and the outline of every day
      tint    - glass panel colour: a deep or pale version of the wallpaper,
                so the panel lifts the text without hiding the desktop
    """
    if not colors:
        return None
    bright = _median_brightness(colors)
    dark = bright < DARK_BELOW
    r = sum(c[0] for c in colors) / len(colors) / 255.0
    g = sum(c[1] for c in colors) / len(colors) / 255.0
    b = sum(c[2] for c in colors) / len(colors) / 255.0
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.12:
        # Grey or black-and-white wallpaper: no hue to oppose, so use a
        # clear blue that reads on both.
        ah = 0.58
    else:
        ah = (h + 0.5) % 1.0
    if dark:
        ar, ag, ab = colorsys.hls_to_rgb(ah, 0.70, 0.90)
        tr, tg, tb = colorsys.hls_to_rgb(h, 0.07, min(s, 0.35))
    else:
        ar, ag, ab = colorsys.hls_to_rgb(ah, 0.40, 0.85)
        tr, tg, tb = colorsys.hls_to_rgb(h, 0.97, min(s, 0.30))

    def _hex(x, y, z):
        return "#%02x%02x%02x" % (int(round(x * 255)), int(round(y * 255)),
                                  int(round(z * 255)))

    return {
        "dark": dark,
        "ink": LIGHT_INK if dark else DARK_INK,
        "accent": _hex(ar, ag, ab),
        "tint": _hex(tr, tg, tb),
    }


def analyze(rect, screen=None):
    """Read the wallpaper under rect and return palette_from_colors()."""
    if screen is None:
        app = QApplication.instance()
        screen = app.primaryScreen() if app is not None else None
    if screen is None or rect.width() <= 0 or rect.height() <= 0:
        return None
    return palette_from_colors(_sample_colors(rect, screen))


def auto_ink(rect, screen=None):
    pal = analyze(rect, screen)
    return pal["ink"] if pal else None


def auto_accent(rect, screen=None):
    """An accent colour that opposes the wallpaper's average colour."""
    pal = analyze(rect, screen)
    return pal["accent"] if pal else None
