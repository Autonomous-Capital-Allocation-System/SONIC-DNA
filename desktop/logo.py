"""The Sonic DNA mark drawn as vectors (double helix between mirrored sound-wave bars).

Same geometry as the approved logo files (Quietwire/LOGOS & MOCKUPS/SONIC DNA/Claude-vector-2026-12-12),
on a 200 x 200 grid, so it stays sharp at any size and takes each skin's colours.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

_A, _Y0, _Y1, _CX = 27.0, 14.0, 186.0, 100.0
_T = (_Y1 - _Y0) / 3.0


def _strand(phase: float) -> QPainterPath:
    path = QPainterPath()
    y = _Y0
    while y <= _Y1 + 1e-6:
        p = QPointF(_CX + _A * math.cos(math.pi * (y - _Y0) / _T + phase), y)
        path.moveTo(p) if y == _Y0 else path.lineTo(p)
        y += 1.0
    return path


def _rungs() -> QPainterPath:
    path = QPainterPath()
    y = _Y0 + 7
    while y < _Y1 - 4:
        xa = _CX + _A * math.cos(math.pi * (y - _Y0) / _T)
        xb = 2 * _CX - xa
        if abs(xa - xb) > 14:
            lo, hi = sorted((xa, xb))
            path.moveTo(lo + 6, y)
            path.lineTo(hi - 6, y)
        y += 8.6
    return path


def _bars() -> QPainterPath:
    path = QPainterPath()
    for x, h in zip((62, 50, 39, 29), (86, 64, 46, 30)):
        for xx in (x, 200 - x):
            path.moveTo(xx, 100 - h / 2)
            path.lineTo(xx, 100 + h / 2)
    return path


STRAND_A, STRAND_B, RUNGS, BARS = _strand(0.0), _strand(math.pi), _rungs(), _bars()


def paint_mark(p: QPainter, rect: QRectF, colours: tuple[str, str, str]) -> None:
    """Draw the mark into ``rect`` (kept square and centred) with a three-stop gradient."""
    side = min(rect.width(), rect.height())
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.center().x() - side / 2, rect.center().y() - side / 2)
    p.scale(side / 200.0, side / 200.0)
    g = QLinearGradient(20, 60, 180, 140)
    for stop, c in zip((0.0, 0.5, 1.0), colours):
        g.setColorAt(stop, QColor(c))
    brush = QBrush(g)

    def stroke(path: QPainterPath, width: float, opacity: float = 1.0) -> None:
        pen = QPen(brush, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setOpacity(opacity)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    stroke(RUNGS, 4.0, 0.85)
    stroke(STRAND_B, 9.5)
    stroke(STRAND_A, 9.5)
    stroke(BARS, 6.0)
    p.setOpacity(1.0)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(brush)
    for cx in (20, 180):
        p.drawEllipse(QPointF(cx, 100), 3.4, 3.4)
    p.restore()


class HelixMark(QWidget):
    """The logo as a widget. Clicking it counts toward the hidden Genesis artifact."""

    clicked = Signal()

    def __init__(self, size: int = 112, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.colours: tuple[str, str, str] = ("#2ef2ff", "#5b7cff", "#9b4dff")
        self.setAccessibleName("Sonic DNA logo")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_colours(self, colours: tuple[str, str, str], glow: str | None) -> None:
        self.colours = colours
        if glow:
            fx = QGraphicsDropShadowEffect(self)
            fx.setBlurRadius(34)
            fx.setOffset(0, 0)
            c = QColor(glow)
            c.setAlpha(150)
            fx.setColor(c)
            self.setGraphicsEffect(fx)
        else:
            self.setGraphicsEffect(None)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        paint_mark(p, QRectF(self.rect()).adjusted(2, 2, -2, -2), self.colours)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
