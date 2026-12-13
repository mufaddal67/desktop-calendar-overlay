"""Small painted widgets for the app windows: switches, line icons, chips.

They read their colours from ui.theme.current(), which every call to
settings_qss() updates, so they follow light and dark mode and the accent.
Everything is drawn with QPainter, so it looks the same on Windows and macOS
and needs no image files.
"""
import os
import sys

from PyQt6.QtCore import (Qt, QPointF, QRectF, QSize, QPropertyAnimation,
                          QEasingCurve, pyqtProperty, pyqtSignal)
from PyQt6.QtGui import (QColor, QFont, QFontMetrics, QIcon, QPainter,
                         QPainterPath, QPen, QPixmap)
from PyQt6.QtWidgets import QAbstractButton, QCheckBox, QSizePolicy

from ui import theme


def colors_for(widget):
    """The colours of the window this widget is in (see SettingsWindow)."""
    try:
        own = getattr(widget.window(), "theme_colors", None)
    except RuntimeError:
        own = None
    return own or theme.current()


class Toggle(QCheckBox):
    """A switch. Text on the left, the switch on the right.

    It is a QCheckBox underneath, so isChecked(), setChecked() and toggled
    work as before. Click anywhere on the row to flip it.
    """

    TRACK_W, TRACK_H = 38, 22

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._pos = 0.0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding if text
                           else QSizePolicy.Policy.Fixed,
                           QSizePolicy.Policy.Fixed)
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    # The knob position, 0 (off) to 1 (on), animated.
    def _get_knob(self):
        return self._pos

    def _set_knob(self, value):
        self._pos = float(value)
        self.update()

    knob = pyqtProperty(float, fget=_get_knob, fset=_set_knob)

    def _animate(self, on):
        if not self.isVisible():
            self._pos = 1.0 if on else 0.0
            self.update()
            return
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on):
        super().setChecked(on)
        if not self.isVisible():
            self._pos = 1.0 if on else 0.0

    def showEvent(self, event):
        self._pos = 1.0 if self.isChecked() else 0.0
        super().showEvent(event)

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        w = self.TRACK_W + 4
        if self.text():
            w += fm.horizontalAdvance(self.text()) + 18
        return QSize(w, max(self.TRACK_H + 6, fm.height() + 8))

    def minimumSizeHint(self):
        if not self.text():
            return self.sizeHint()
        return QSize(self.TRACK_W + 80, self.sizeHint().height())

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        t = colors_for(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled = self.isEnabled()
        r = self.rect()
        tw, th = self.TRACK_W, self.TRACK_H
        track = QRectF(r.right() - tw - 1, (r.height() - th) / 2, tw, th)
        if self.text():
            p.setPen(QColor(t["ink2"] if enabled else t["muted2"]))
            p.setFont(self.font())
            text_rect = QRectF(0, 0, track.left() - 14, r.height())
            fm = QFontMetrics(self.font())
            text = fm.elidedText(self.text(), Qt.TextElideMode.ElideRight,
                                 int(text_rect.width()))
            p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter
                       | Qt.AlignmentFlag.AlignLeft, text)
        off = QColor(t["surface3"])
        on = QColor(t["accent"])
        k = self._pos
        fill = QColor(int(off.red() + (on.red() - off.red()) * k),
                      int(off.green() + (on.green() - off.green()) * k),
                      int(off.blue() + (on.blue() - off.blue()) * k))
        if not enabled:
            fill.setAlpha(110)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(track, th / 2, th / 2)
        if self.underMouse() and enabled:
            p.setBrush(QColor(255, 255, 255, 22) if t["dark"] else QColor(0, 0, 0, 14))
            p.drawRoundedRect(track, th / 2, th / 2)
        d = th - 6
        x = track.left() + 3 + (tw - d - 6) * k
        knob = QRectF(x, track.top() + 3, d, d)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(knob.translated(0, 1))
        p.setBrush(QColor("#ffffff") if enabled else QColor(255, 255, 255, 190))
        p.drawEllipse(knob)
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(t["accent"]), 1.5))
            p.drawRoundedRect(track.adjusted(-2, -2, 2, 2), th / 2 + 2, th / 2 + 2)
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class ColorChip(QAbstractButton):
    """A round colour preset. Emits picked(colour)."""

    picked = pyqtSignal(str)

    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.color = QColor(color).name()
        self.selected = False
        self.setFixedSize(26, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self.color.upper())
        self.clicked.connect(lambda: self.picked.emit(self.color))

    def set_selected(self, on):
        if self.selected != on:
            self.selected = on
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        if self.selected:
            p.setPen(QPen(QColor(self.color), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
            r = r.adjusted(2, 2, -2, -2)
        elif self.underMouse():
            r = r.adjusted(-1, -1, 1, 1)
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.setBrush(QColor(self.color))
        p.drawEllipse(r)
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class PresetTile(QAbstractButton):
    """A colour preset: a small calendar drawn in the preset's colours.

    Emits picked(preset), the preset being the dict it was made with.
    """

    picked = pyqtSignal(dict)

    def __init__(self, preset, parent=None):
        super().__init__(parent)
        self.preset = dict(preset)
        self.selected = False
        self.setFixedSize(112, 86)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self.preset["name"])
        self.setAccessibleName(self.preset["name"] + " colour preset")
        self.clicked.connect(lambda: self.picked.emit(self.preset))

    def set_selected(self, on):
        if self.selected != on:
            self.selected = on
            self.update()

    def paintEvent(self, event):
        t = colors_for(self)
        pr = self.preset
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(self.rect()).adjusted(2, 2, -2, -20)
        if self.underMouse() and not self.selected:
            card = card.adjusted(-1, -1, 1, 1)
        # The panel, top colour to bottom colour.
        from PyQt6.QtGui import QLinearGradient
        g = QLinearGradient(card.topLeft(), card.bottomLeft())
        g.setColorAt(0, QColor(pr["gradient_start"]))
        g.setColorAt(1, QColor(pr["gradient_end"]))
        path = QPainterPath()
        path.addRoundedRect(card, 9, 9)
        p.fillPath(path, g)
        accent = QColor(pr["accent"])
        ink = QColor(pr["text_color"])
        # A tiny month: title, three rows of days, today in the accent.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        p.drawRoundedRect(QRectF(card.x() + 9, card.y() + 8, 34, 5), 2.5, 2.5)
        cw = (card.width() - 18) / 6
        for row in range(3):
            for col in range(6):
                cell = QRectF(card.x() + 9 + col * cw, card.y() + 20 + row * 14,
                              cw - 3, 10)
                if (row, col) == (1, 3):
                    p.setBrush(accent)
                else:
                    c = QColor(ink)
                    c.setAlpha(38)
                    p.setBrush(c)
                p.drawRoundedRect(cell, 3, 3)
        # Outline: the accent when chosen, a soft line otherwise.
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.selected:
            p.setPen(QPen(QColor(t.get("accent", "#5b8cff")), 2))
        else:
            p.setPen(QPen(QColor(0, 0, 0, 45), 1))
        p.drawPath(path)
        # Name underneath.
        p.setPen(QColor(t.get("ink", "#111318") if self.selected
                        else t.get("muted", "#646b78")))
        f = QFont(self.font())
        f.setPointSizeF(max(7.5, f.pointSizeF() - 0.5))
        if self.selected:
            f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, self.height() - 18, self.width(), 16),
                   Qt.AlignmentFlag.AlignCenter, pr["name"])
        p.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


# ---------------------------------------------------------------- icons

def _stroke(p, color, width=1.6):
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _draw_icon(p, name, color):
    """Line icons on a 20 x 20 grid."""
    _stroke(p, color)
    if name == "appearance":
        # A paint drop beside a small palette of dots.
        p.drawEllipse(QRectF(3, 3, 14, 14))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        for cx, cy in ((7.2, 8), (10, 6.2), (12.8, 8), (7.6, 11.6)):
            p.drawEllipse(QPointF(cx, cy), 1.25, 1.25)
        _stroke(p, color)
        p.drawEllipse(QRectF(11, 10.8, 3.4, 3.4))
    elif name == "placement":
        p.drawRoundedRect(QRectF(2.5, 3.5, 15, 10.5), 2, 2)
        p.drawLine(QPointF(7.5, 17), QPointF(12.5, 17))
        p.drawLine(QPointF(10, 14), QPointF(10, 17))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(11, 5.5, 4.5, 4), 1, 1)
    elif name == "clock":
        p.drawEllipse(QRectF(2.8, 2.8, 14.4, 14.4))
        p.drawLine(QPointF(10, 10), QPointF(10, 6))
        p.drawLine(QPointF(10, 10), QPointF(13, 11.6))
    elif name == "calendars":
        p.drawRoundedRect(QRectF(2.8, 4, 14.4, 13), 2.4, 2.4)
        p.drawLine(QPointF(2.8, 8), QPointF(17.2, 8))
        p.drawLine(QPointF(7, 2.5), QPointF(7, 5.2))
        p.drawLine(QPointF(13, 2.5), QPointF(13, 5.2))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        for cx, cy in ((7, 11.2), (10, 11.2), (13, 11.2), (7, 14), (10, 14)):
            p.drawEllipse(QPointF(cx, cy), 0.95, 0.95)
    elif name == "days":
        p.drawRoundedRect(QRectF(3, 3, 14, 14), 3, 3)
        p.drawPolyline([QPointF(6.5, 10.2), QPointF(9, 12.6), QPointF(13.6, 7.4)])
    elif name == "sync":
        path = QPainterPath()
        path.arcMoveTo(QRectF(4, 4, 12, 12), 30)
        path.arcTo(QRectF(4, 4, 12, 12), 30, 150)
        p.drawPath(path)
        path = QPainterPath()
        path.arcMoveTo(QRectF(4, 4, 12, 12), 210)
        path.arcTo(QRectF(4, 4, 12, 12), 210, 150)
        p.drawPath(path)
        p.drawPolyline([QPointF(2.6, 7.4), QPointF(4.2, 10.2), QPointF(6.8, 8.6)])
        p.drawPolyline([QPointF(17.4, 12.6), QPointF(15.8, 9.8), QPointF(13.2, 11.4)])
    elif name == "sparkle":
        path = QPainterPath()
        path.moveTo(10, 2.5)
        path.quadTo(10.8, 9.2, 17.5, 10)
        path.quadTo(10.8, 10.8, 10, 17.5)
        path.quadTo(9.2, 10.8, 2.5, 10)
        path.quadTo(9.2, 9.2, 10, 2.5)
        p.drawPath(path)
    elif name == "globe":
        p.drawEllipse(QRectF(3, 3, 14, 14))
        p.drawEllipse(QRectF(7, 3, 6, 14))
        p.drawLine(QPointF(3.4, 10), QPointF(16.6, 10))


def line_icon(name, color, size=20):
    """A crisp QIcon of one of the line icons, in the given colour."""
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance()
    dpr = 2.0
    try:
        if app is not None and app.primaryScreen() is not None:
            dpr = max(2.0, app.primaryScreen().devicePixelRatio())
    except Exception:
        pass
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 20.0, size / 20.0)
    _draw_icon(p, name, color)
    p.end()
    return QIcon(pm)


def nav_icon(name, idle, active):
    """Icon that is muted normally and full colour when its row is selected."""
    icon = QIcon()
    for mode, colour in ((QIcon.Mode.Normal, idle), (QIcon.Mode.Active, idle),
                         (QIcon.Mode.Selected, active)):
        pm = line_icon(name, colour).pixmap(QSize(20, 20))
        icon.addPixmap(pm, mode, QIcon.State.Off)
    return icon


def badge_pixmap(text, fill, size=36, ink="#ffffff", font_family=None):
    """A rounded square with one or two letters, for calendar providers."""
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance()
    dpr = 2.0
    try:
        if app is not None and app.primaryScreen() is not None:
            dpr = max(2.0, app.primaryScreen().devicePixelRatio())
    except Exception:
        pass
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.28, size * 0.28)
    f = QFont(font_family) if font_family else QFont()
    f.setBold(True)
    f.setPixelSize(int(size * (0.44 if len(text) == 1 else 0.34)))
    p.setFont(f)
    p.setPen(QColor(ink))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, text)
    p.end()
    return pm


def app_icon_pixmap(size=30):
    """The app's own icon, from assets/icon.png, or None."""
    here = os.path.dirname(os.path.abspath(__file__))
    roots = [getattr(sys, "_MEIPASS", ""),
             os.path.dirname(os.path.dirname(here)),
             os.path.dirname(here)]
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        # Inside a .app the data files can sit in Contents/Resources.
        exe_dir = os.path.dirname(sys.executable)
        roots.append(os.path.join(os.path.dirname(exe_dir), "Resources"))
    for root in roots:
        path = os.path.join(root, "assets", "icon.png") if root else ""
        if path and os.path.exists(path):
            pm = QPixmap(path)
            if not pm.isNull():
                from PyQt6.QtWidgets import QApplication
                app = QApplication.instance()
                dpr = 2.0
                try:
                    dpr = max(2.0, app.primaryScreen().devicePixelRatio())
                except Exception:
                    pass
                pm = pm.scaled(int(size * dpr), int(size * dpr),
                               Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
                pm.setDevicePixelRatio(dpr)
                return pm
    return None
