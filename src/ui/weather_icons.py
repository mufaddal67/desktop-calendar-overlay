"""The calendar's own weather icons: bold, solid shapes.

Every icon is built on a 100 x 100 grid from a few heavy shapes. Where two
shapes meet, a clear gap is cut between them, so an icon still reads at 30
pixels and on any wallpaper. The styles only change how the shapes are
painted, never the shapes.
"""
import math
from functools import lru_cache

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QTransform

# (saved value, name in Settings)
STYLES = (("solid", "Solid"), ("duotone", "Two-tone"),
          ("color", "Colour"), ("line", "Bold outline"))
DEFAULT_STYLE = "solid"
# Styles saved by 1.6.7 to 1.6.15.
_OLD_STYLES = {"outline": "line", "soft": "duotone"}

GAP = 6.5         # clear space between two shapes
LINE = 8.0        # stroke of the outline style

_ON_DARK = {"sun": "#ffc933", "moon": "#ffe08a", "cloud": "#f4f7fc",
            "drop": "#58b4ff", "snow": "#c4ebff", "bolt": "#ffc933",
            "mist": "#c3cedd"}
_ON_LIGHT = {"sun": "#e88a00", "moon": "#6a5bd0", "cloud": "#4b5a70",
             "drop": "#1473d6", "snow": "#2a93c9", "bolt": "#e88a00",
             "mist": "#738198"}


def normal_style(style):
    """A style that exists, for any saved value."""
    style = _OLD_STYLES.get(style, style)
    return style if style in dict(STYLES) else DEFAULT_STYLE


# ---- shapes ----
def _circle(x, y, r):
    path = QPainterPath()
    path.addEllipse(QPointF(x, y), r, r)
    return path


def _bar(x1, y1, x2, y2, width):
    """A thick line with round ends, as a filled shape."""
    line = QPainterPath(QPointF(x1, y1))
    line.lineTo(x2, y2)
    pen = QPainterPathStroker()
    pen.setWidth(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    return pen.createStroke(line).simplified()


def _grown(path, by):
    pen = QPainterPathStroker()
    pen.setWidth(by * 2)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return path.united(pen.createStroke(path)).simplified()


def _placed(path, scale, dx, dy):
    return QTransform(scale, 0, 0, scale, dx, dy).map(path)


def _cloud(scale=1.0, dx=0.0, dy=0.0):
    base = QPainterPath()
    base.addRect(QRectF(27, 58, 45, 24))
    path = (_circle(27, 62, 20).united(_circle(49, 45, 26))
            .united(_circle(73, 60, 22)).united(base)).simplified()
    return _placed(path, scale, dx, dy)


def _sun(x, y, scale=1.0):
    disc = _circle(x, y, 21 * scale)
    rays = QPainterPath()
    for i in range(8):
        a = i * math.pi / 4
        c, s = math.cos(a), math.sin(a)
        rays = rays.united(_bar(x + c * 34 * scale, y + s * 34 * scale,
                                x + c * 43 * scale, y + s * 43 * scale,
                                10 * scale))
    return disc, rays


def _moon(x, y, r):
    return _circle(x, y, r).subtracted(
        _circle(x + r * 0.52, y - r * 0.36, r * 0.82)).simplified()


def _bolt():
    path = QPainterPath(QPointF(55, 47))
    for x, y in ((35, 74), (48, 74), (41, 97), (67, 66), (53, 66), (62, 47)):
        path.lineTo(x, y)
    path.closeSubpath()
    return _grown(path, 1.6)


@lru_cache(maxsize=None)
def _parts(condition, night):
    """[(role, shape, can be an outline, area to cut away)] for one condition."""
    if condition == "clear":
        if night:
            return [("moon", _moon(48, 51, 38), True, None)]
        disc, rays = _sun(50, 50)
        return [("sun", disc, True, None), ("sun", rays, False, None)]
    if condition == "partly":
        cloud = _cloud(0.80, 18, 22)
        keep_out = _grown(cloud, GAP)
        parts = []
        if night:
            parts.append(("moon", _moon(33, 34, 27), True, keep_out))
        else:
            disc, rays = _sun(35, 37, 0.76)
            parts.append(("sun", disc, True, keep_out))
            # Drop rays the cloud would cut to a stub.
            whole = QPainterPath()
            for i in range(8):
                a = i * math.pi / 4
                c, s = math.cos(a), math.sin(a)
                ray = _bar(35 + c * 25.8, 37 + s * 25.8,
                           35 + c * 32.7, 37 + s * 32.7, 7.6)
                if not ray.intersects(keep_out):
                    whole = whole.united(ray)
            parts.append(("sun", whole, False, None))
        parts.append(("cloud", cloud, True, None))
        return parts
    if condition == "rain":
        drops = QPainterPath()
        for x, drop in ((32, 0), (53, 7), (74, 0)):
            drops = drops.united(_bar(x, 76 + drop, x - 5, 88 + drop, 9))
        return [("cloud", _cloud(0.84, 8, -4), True, None), ("drop", drops, False, None)]
    if condition == "snow":
        flakes = QPainterPath()
        for x, y in ((29, 77), (50, 85), (71, 77), (36, 93), (64, 93)):
            flakes = flakes.united(_circle(x, y, 5.2))
        return [("cloud", _cloud(0.84, 8, -4), True, None), ("snow", flakes, False, None)]
    if condition == "storm":
        bolt = _bolt()
        return [("cloud", _cloud(0.88, 6, -3), True, _grown(bolt, GAP)),
                ("bolt", bolt, False, None)]
    if condition == "fog":
        bars = _bar(16, 78, 70, 78, 9).united(_bar(34, 93, 86, 93, 9))
        return [("cloud", _cloud(0.80, 10, -1), True, None), ("mist", bars, False, None)]
    return [("cloud", _cloud(1.0, 0, -1), True, None)]


def _outline(path):
    """The rim of a shape, kept inside it so nothing grows or touches."""
    pen = QPainterPathStroker()
    pen.setWidth(LINE * 2)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen.createStroke(path).intersected(path)


@lru_cache(maxsize=None)
def _shapes(condition, night, line):
    shapes = []
    for role, path, rim, cut in _parts(condition, night):
        if line and rim:
            path = _outline(path)
        shapes.append((role, path.subtracted(cut) if cut else path))
    return shapes


def draw_weather_icon(p, rect, condition, style, ink, dark=True, night=False):
    """Paint an icon into rect. ink is the calendar's own text colour."""
    style = normal_style(style)
    ink = QColor(ink)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    side = min(rect.width(), rect.height())
    p.translate(rect.center().x() - side / 2, rect.center().y() - side / 2)
    p.scale(side / 100.0, side / 100.0)
    for role, path in _shapes(condition or "cloudy", bool(night), style == "line"):
        colour = QColor(ink)
        if style == "color":
            colour = QColor((_ON_DARK if dark else _ON_LIGHT)[role])
        elif style == "duotone" and role in ("cloud", "mist"):
            colour.setAlphaF(ink.alphaF() * 0.55)
        p.setBrush(colour)
        p.drawPath(path)
    p.restore()
