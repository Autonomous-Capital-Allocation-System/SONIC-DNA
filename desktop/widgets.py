"""Card-layout building blocks: painted skin background, line icons, the Founders VIP shimmer,
skin tiles and the Settings > Appearance dialog."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QVBoxLayout, QWidget,
)

from desktop.logo import paint_mark
from desktop.skins import FOUNDERS, PUBLIC, SKINS, Skin

SCALE_LABELS = {1.0: "100%", 1.25: "125%", 1.5: "150%"}


# ----------------------------------------------------------------------------- background
def paint_background(p: QPainter, rect: QRectF, skin: Skin, radius: float = 0.0) -> None:
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if radius:
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)
    if skin.linear:
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        for stop, c in skin.linear:
            g.setColorAt(stop, QColor(c))
        p.fillRect(rect, g)
    else:
        p.fillRect(rect, QColor(skin.base))
        span = max(rect.width(), rect.height())
        for (fx, fy, fr), colour in skin.blobs:
            centre = QPointF(rect.left() + fx * rect.width(), rect.top() + fy * rect.height())
            g = QRadialGradient(centre, fr * span)
            c = QColor(colour)
            g.setColorAt(0.0, c)
            c2 = QColor(colour)
            c2.setAlpha(0)
            g.setColorAt(1.0, c2)
            p.fillRect(rect, g)
    p.restore()


class SkinBackground(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("root")
        self.skin: Skin = SKINS["02"]
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        paint_background(p, QRectF(self.rect()), self.skin)


# ----------------------------------------------------------------------------- icons
def line_icon(kind: str, colour: str, size: int = 20) -> QIcon:
    """Small stroke icons (no SVG module needed): gear, expand, collapse, lock."""
    dpr = 3
    pix = QPixmap(size * dpr, size * dpr)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size * dpr / 24.0, size * dpr / 24.0)
    p.setPen(QPen(QColor(colour), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if kind == "gear":
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        p.drawEllipse(QPointF(12, 12), 7.0, 7.0)
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(12 + 7.0 * math.cos(a), 12 + 7.0 * math.sin(a)),
                       QPointF(12 + 9.6 * math.cos(a), 12 + 9.6 * math.sin(a)))
    elif kind in ("expand", "collapse"):
        path = QPainterPath()
        if kind == "expand":
            path.moveTo(15, 3); path.lineTo(21, 3); path.lineTo(21, 9)
            path.moveTo(9, 21); path.lineTo(3, 21); path.lineTo(3, 15)
            path.moveTo(21, 3); path.lineTo(14, 10)
            path.moveTo(3, 21); path.lineTo(10, 14)
        else:
            path.moveTo(4, 14); path.lineTo(10, 14); path.lineTo(10, 20)
            path.moveTo(20, 10); path.lineTo(14, 10); path.lineTo(14, 4)
            path.moveTo(14, 10); path.lineTo(21, 3)
            path.moveTo(3, 21); path.lineTo(10, 14)
        p.drawPath(path)
    elif kind == "lock":
        p.drawRoundedRect(QRectF(4, 11, 16, 10), 2, 2)
        path = QPainterPath()
        path.moveTo(8, 11)
        path.lineTo(8, 7)
        path.arcTo(QRectF(8, 3, 8, 8), 180, -180)
        path.lineTo(16, 11)
        p.drawPath(path)
    p.end()
    pix.setDevicePixelRatio(dpr)
    return QIcon(pix)


# ----------------------------------------------------------------------------- VIP shimmer
class Shimmer(QWidget):
    """Founders VIP: a slow light sweep across the card every few seconds, plus three twinkles.
    Transparent to the mouse; switched off by "Reduce motion"."""

    PERIOD_MS = 6000
    SWEEP_MS = 1800
    SPARKS = ((0.15, 0.07, 0.0), (0.86, 0.17, 0.35), (0.10, 0.36, 0.7))

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.t = 0
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._tick)
        self.hide()

    def set_active(self, on: bool) -> None:
        if on:
            self.setGeometry(self.parentWidget().rect())
            self.show()
            self.raise_()
            self.timer.start()
        else:
            self.timer.stop()
            self.hide()

    @property
    def active(self) -> bool:
        return self.timer.isActive()

    def _tick(self) -> None:
        self.t = (self.t + self.timer.interval()) % self.PERIOD_MS
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if self.t < self.SWEEP_MS:  # the light band
            x = -0.5 * w + (self.t / self.SWEEP_MS) * 2.0 * w
            band = 0.28 * w
            g = QLinearGradient(QPointF(x - band, 0), QPointF(x + band, h * 0.25))
            g.setColorAt(0.0, QColor(255, 240, 200, 0))
            g.setColorAt(0.5, QColor(255, 240, 200, 46))
            g.setColorAt(1.0, QColor(255, 240, 200, 0))
            p.fillRect(self.rect(), g)
        for fx, fy, offset in self.SPARKS:  # twinkles: fade in and out on a 2.6 s cycle
            phase = ((self.t / 2600.0) + offset) % 1.0
            a = max(0.0, math.sin(phase * math.pi))
            r = 1.5 + 2.0 * a
            c = QColor(255, 244, 200, int(230 * a))
            g = QRadialGradient(QPointF(fx * w, fy * h), r * 3)
            g.setColorAt(0.0, c)
            g.setColorAt(1.0, QColor(255, 244, 200, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(fx * w, fy * h), r * 3, r * 3)


# ----------------------------------------------------------------------------- skin tiles
class SkinTile(QAbstractButton):
    def __init__(self, skin: Skin, locked: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.skin = skin
        self.locked = locked
        self.setCheckable(True)
        self.setEnabled(not locked)
        self.setFixedSize(150, 150)
        self.setCursor(Qt.CursorShape.PointingHandCursor if not locked else Qt.CursorShape.ArrowCursor)
        name = "Founders only" if locked else skin.name
        self.setAccessibleName(f"{name} skin")
        self.setToolTip("Founders only" if locked else skin.name)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        s = self.skin
        if self.locked:
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, QColor(240, 185, 74, 50))
            g.setColorAt(1, QColor(255, 255, 255, 10))
            p.setBrush(QBrush(g))
            pen = QPen(QColor(240, 200, 106, 150), 1.5, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawRoundedRect(r, 18, 18)
            line_icon("lock", "#f0c86a", 28).paint(p, int(r.center().x() - 14), int(r.top() + 34), 28, 28)
            p.setPen(QColor("#f6e3b0"))
            f = QFont(self.font())
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(r.left(), r.top() + 72, r.width(), 22), Qt.AlignmentFlag.AlignCenter, "Founders only")
            f.setBold(False)
            p.setFont(f)
            p.setPen(QColor("#d8c391"))
            p.drawText(QRectF(r.left(), r.top() + 94, r.width(), 20), Qt.AlignmentFlag.AlignCenter, "VIP gold")
            return
        paint_background(p, r, s, 18)
        ring = QColor(s.c1) if self.isChecked() else QColor(255, 255, 255, 40) if not s.light else QColor(0, 0, 0, 30)
        p.setPen(QPen(ring, 3 if self.isChecked() else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 18, 18)
        paint_mark(p, QRectF(r.center().x() - 30, r.top() + 14, 60, 60), s.gradient)
        p.setPen(QColor(s.text))
        f = QFont(self.font())
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
        p.setFont(f)
        p.drawText(QRectF(r.left(), r.top() + 80, r.width(), 22), Qt.AlignmentFlag.AlignCenter, "SONIC DNA")
        f.setBold(False)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
        p.setFont(f)
        p.setPen(QColor(s.muted))
        label = s.name + (" (default)" if s.id == "02" else "")
        p.drawText(QRectF(r.left() + 4, r.top() + 102, r.width() - 8, 34),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, label)


# ----------------------------------------------------------------------------- appearance dialog
class AppearanceDialog(QDialog):
    skin_chosen = Signal(str)
    scale_chosen = Signal(float)
    expanded_chosen = Signal(bool)
    motion_chosen = Signal(bool)  # True = reduce motion
    load_pass = Signal()
    auto_update_chosen = Signal(bool)
    check_updates = Signal()

    def __init__(self, skin_id: str, scale: float, expanded: bool, reduce_motion: bool,
                 is_founder: bool, parent=None, auto_update: bool = True, update_status: str = "") -> None:
        super().__init__(parent)
        self.skin: Skin | None = None
        self.setWindowTitle("Sonic DNA settings")
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(16)
        lay.addWidget(QLabel("Appearance", objectName="title"))
        lay.addWidget(QLabel("Your skin applies to the app and the plugin.", objectName="muted"))

        tiles = QWidget(objectName="tiles")
        grid = QGridLayout(tiles)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(12)
        self.skin_group = QButtonGroup(self)
        self.tiles: dict[str, SkinTile] = {}
        for i, sid in enumerate(PUBLIC + [FOUNDERS]):
            tile = SkinTile(SKINS[sid], locked=(sid == FOUNDERS and not is_founder))
            tile.setChecked(sid == skin_id)
            tile.clicked.connect(lambda _=False, s=sid: self.skin_chosen.emit(s))
            self.skin_group.addButton(tile)
            self.tiles[sid] = tile
            grid.addWidget(tile, i // 5, i % 5)
        lay.addWidget(tiles)
        if not is_founder:
            row = QHBoxLayout()
            row.addWidget(QLabel("Have an ACAS Founders pass?", objectName="muted"))
            btn = QPushButton("Load Founders pass...", objectName="link")
            btn.clicked.connect(self.load_pass.emit)
            row.addWidget(btn)
            row.addStretch(1)
            lay.addLayout(row)

        opts = QHBoxLayout()
        opts.setSpacing(28)
        size_col = QVBoxLayout()
        size_col.addWidget(QLabel("Text size", objectName="section"))
        size_row = QHBoxLayout()
        size_row.setSpacing(6)
        self.scale_group = QButtonGroup(self)
        for value, text in SCALE_LABELS.items():
            b = QPushButton(text, objectName="filter")
            b.setCheckable(True)
            b.setChecked(abs(value - scale) < 0.01)
            b.clicked.connect(lambda _=False, v=value: self.scale_chosen.emit(v))
            self.scale_group.addButton(b)
            size_row.addWidget(b)
        size_col.addLayout(size_row)
        opts.addLayout(size_col)

        mode_col = QVBoxLayout()
        mode_col.addWidget(QLabel("Window", objectName="section"))
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self.mode_group = QButtonGroup(self)
        for value, text in ((False, "Compact card"), (True, "Expanded")):
            b = QPushButton(text, objectName="filter")
            b.setCheckable(True)
            b.setChecked(value == expanded)
            b.clicked.connect(lambda _=False, v=value: self.expanded_chosen.emit(v))
            self.mode_group.addButton(b)
            mode_row.addWidget(b)
        mode_col.addLayout(mode_row)
        opts.addLayout(mode_col)
        opts.addStretch(1)
        lay.addLayout(opts)

        self.reduce = QCheckBox("Reduce motion (turns off the shimmer and sparkle animation)")
        self.reduce.setChecked(reduce_motion)
        self.reduce.toggled.connect(self.motion_chosen.emit)
        lay.addWidget(self.reduce)

        lay.addWidget(QLabel("Updates", objectName="section"))
        up_row = QHBoxLayout()
        self.auto_update = QCheckBox("Check for updates automatically (once a day)")
        self.auto_update.setChecked(auto_update)
        self.auto_update.toggled.connect(self.auto_update_chosen.emit)
        up_row.addWidget(self.auto_update)
        up_row.addStretch(1)
        self.btn_check_updates = QPushButton("Check now", objectName="link")
        self.btn_check_updates.clicked.connect(self.check_updates.emit)
        up_row.addWidget(self.btn_check_updates)
        lay.addLayout(up_row)
        self.update_status = QLabel(update_status or "Updates are signed by ACAS and checked before they are kept.",
                                    objectName="muted")
        self.update_status.setWordWrap(True)
        lay.addWidget(self.update_status)

        close = QPushButton("Done", objectName="primary")
        close.clicked.connect(self.accept)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(close)
        lay.addLayout(bottom)

    def set_update_status(self, text: str) -> None:
        if text:
            self.update_status.setText(text)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        for sid, tile in self.tiles.items():
            tile.setChecked(sid == skin.id)
        self.update()

    def paintEvent(self, event) -> None:
        if self.skin is None:
            return super().paintEvent(event)
        p = QPainter(self)
        paint_background(p, QRectF(self.rect()), self.skin)
