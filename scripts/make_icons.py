"""Draw the Sonic DNA icon (helix + sound-wave mark, Midnight glass) and export every size.

Outputs (committed, so CI never needs Pillow):
  assets/SonicDNA_logo.png        1024 px master
  assets/SonicDNA.ico             Windows (16..256)
  assets/SonicDNA.icns            macOS
  design/assets/sonic-dna-logo-512.png   Discord release cards

Usage: .venv\\Scripts\\python scripts/make_icons.py   (needs PySide6 + Pillow)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]


def draw(size: int = 1024):
    """The approved mark (desktop/logo.py) on a Midnight-glass tile (skin 02), with a soft glow."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QRadialGradient

    sys.path.insert(0, str(ROOT))
    _app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841 (fonts/painting need an app)
    from desktop.logo import paint_mark
    from desktop.skins import SKINS
    from desktop.widgets import paint_background

    skin = SKINS["02"]
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 1024
    tile = QRectF(40 * s, 40 * s, 944 * s, 944 * s)
    paint_background(p, tile, skin, 210 * s)
    glow = QRadialGradient(QPointF(512 * s, 512 * s), 360 * s)
    c = QColor(skin.c2)
    c.setAlpha(110)
    glow.setColorAt(0, c)
    c.setAlpha(0)
    glow.setColorAt(1, c)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(512 * s, 512 * s), 360 * s, 360 * s)
    paint_mark(p, QRectF(150 * s, 150 * s, 724 * s, 724 * s), skin.gradient)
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
