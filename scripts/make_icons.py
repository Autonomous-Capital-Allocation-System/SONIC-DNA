"""Draw the Sonic DNA icon (a teal double helix that doubles as a waveform) and export every size.

Outputs (committed, so CI never needs Pillow):
  assets/SonicDNA_logo.png        1024 px master
  assets/SonicDNA.ico             Windows (16..256)
  assets/SonicDNA.icns            macOS
  design/assets/sonic-dna-logo-512.png   Discord release cards

Usage: .venv\\Scripts\\python scripts/make_icons.py   (needs PySide6 + Pillow)
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]


def draw(size: int = 1024):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 1024

    # rounded dark tile with a soft teal glow
    tile = QRectF(40 * s, 40 * s, 944 * s, 944 * s)
    bg = QRadialGradient(QPointF(512 * s, 430 * s), 640 * s)
    bg.setColorAt(0, QColor("#0f2a2c"))
    bg.setColorAt(1, QColor("#05080b"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(tile, 210 * s, 210 * s)

    left, right, mid, amp = 200 * s, 824 * s, 512 * s, 190 * s
    turns = 2.0

    def strand(phase: float) -> QPainterPath:
        path = QPainterPath()
        steps = 240
        for i in range(steps + 1):
            t = i / steps
            x = left + (right - left) * t
            y = mid + amp * math.sin(2 * math.pi * turns * t + phase) * (0.55 + 0.45 * math.sin(math.pi * t))
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        return path

    # rungs = waveform bars between the strands
    rung_pen = QPen(QColor(46, 230, 197, 150), 18 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(rung_pen)
    for i in range(1, 16):
        t = i / 16
        x = left + (right - left) * t
        env = 0.55 + 0.45 * math.sin(math.pi * t)
        y1 = mid + amp * math.sin(2 * math.pi * turns * t) * env
        y2 = mid + amp * math.sin(2 * math.pi * turns * t + math.pi) * env
        p.drawLine(QPointF(x, y1), QPointF(x, y2))

    grad = QLinearGradient(QPointF(left, 0), QPointF(right, 0))
    grad.setColorAt(0, QColor("#139c8f"))
    grad.setColorAt(0.6, QColor("#2ee6c5"))
    grad.setColorAt(1, QColor("#4fb3ff"))
    for phase in (0.0, math.pi):
        pen = QPen(grad, 44 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(strand(phase))
    p.end()
    return img


def main() -> int:
    from PIL import Image

    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "design" / "assets").mkdir(parents=True, exist_ok=True)
    master = ROOT / "assets" / "SonicDNA_logo.png"
    if not draw(1024).save(str(master)):
        print("could not save the master PNG", file=sys.stderr)
        return 1
    im = Image.open(master).convert("RGBA")
    im.resize((512, 512), Image.LANCZOS).save(ROOT / "design" / "assets" / "sonic-dna-logo-512.png")
    im.save(ROOT / "assets" / "SonicDNA.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    im.save(ROOT / "assets" / "SonicDNA.icns")
    for f in ("assets/SonicDNA_logo.png", "assets/SonicDNA.ico", "assets/SonicDNA.icns", "design/assets/sonic-dna-logo-512.png"):
        print(f, (ROOT / f).stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
