"""Sonic DNA visual tokens: Qt stylesheets built from a skin (desktop/skins.py) and a text-size scale.

The window background is painted by ``window.SkinBackground``; everything on top of it is frosted
"glass" (translucent panels with a light edge), as in the approved card design of 2026-12-12."""

from __future__ import annotations

import sys

from desktop.skins import DEFAULT, SKINS, Skin

TEXT_SCALES = (1.0, 1.25, 1.5)


def _font() -> str:
    base = "Avenir Next" if sys.platform == "darwin" else "Segoe UI" if sys.platform == "win32" else "Noto Sans"
    return f"'{base}'"


def _rgba(hex_colour: str, alpha: float) -> str:
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {alpha})"


FOIL = ("qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #a86b12, stop:0.35 #f0b94a, stop:0.5 #fff4c8,"
        " stop:0.65 #f0b94a, stop:1 #a86b12)")


def stylesheet(skin: Skin | None = None, scale: float = 1.0) -> str:
    s = skin or SKINS[DEFAULT]

    def px(n: float) -> str:
        return f"{round(n * scale)}px"

    grad = FOIL if s.founders else f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {s.c1}, stop:0.5 {s.c2}, stop:1 {s.c3})"
    field = "rgba(255, 255, 255, 0.75)" if s.light else "rgba(0, 0, 0, 0.28)"
    select = _rgba(s.c2, 0.30)
    return f"""
    * {{ font-family: {_font()}; color: {s.text}; font-size: {px(13)}; }}
    QMainWindow, QDialog {{ background: {s.base}; }}
    QWidget#root, QWidget#cardBody, QWidget#tiles, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
    QLabel {{ background: transparent; }}
    QLabel#wordmark {{ font-size: {px(24)}; font-weight: 700; letter-spacing: 5px; }}
    QLabel#tagline, QLabel#muted {{ color: {s.muted}; font-size: {px(12.5)}; }}
    QLabel#section {{ font-size: {px(15)}; font-weight: 650; }}
    QLabel#title {{ font-size: {px(22)}; font-weight: 650; }}
    QLabel#dropTitle {{ font-size: {px(15)}; font-weight: 650; }}
    QLabel#rowName {{ font-size: {px(13.5)}; font-weight: 600; }}
    QLabel#rowMeta {{ color: {s.muted}; font-size: {px(11.5)}; }}
    QLabel#pill {{ font-size: {px(11.5)}; font-weight: 600; border-radius: 10px; padding: 4px 10px; }}
    QFrame#glass, QFrame#row {{ background: {s.glass}; border: 1px solid {s.edge}; border-radius: 20px; }}
    QFrame#row {{ border-radius: 14px; }}
    QFrame#glass[hover="true"] {{ border: 1px solid {s.c1}; background: {s.glass_hover}; }}
    QPushButton {{
        background: {s.glass}; border: 1px solid {s.edge}; border-radius: 12px;
        padding: 10px 14px; min-height: {px(18)};
    }}
    QPushButton:hover {{ background: {s.glass_hover}; border-color: {s.c2}; }}
    QPushButton:pressed {{ background: {select}; }}
    QPushButton:disabled {{ color: {_rgba(s.text, 0.4)}; }}
    QPushButton#primary {{ background: {grad}; border: 0; color: {s.button_text}; font-weight: 700; padding: 12px 18px; }}
    QPushButton#primary:disabled {{ background: {s.glass}; color: {_rgba(s.text, 0.4)}; }}
    QPushButton#icon {{ padding: 0; min-height: 44px; min-width: 44px; max-height: 44px; max-width: 44px; }}
    QPushButton#link {{ background: transparent; border: 0; color: {s.muted}; font-weight: 600; padding: 4px 6px; min-height: {px(20)}; }}
    QPushButton#link:hover {{ color: {s.text}; text-decoration: underline; }}
    QPushButton#filter:checked {{ background: {select}; border-color: {s.c2}; }}
    QPushButton#founderBadge {{
        background: {FOIL}; border: 0; border-radius: 13px; color: #1a1205; font-weight: 800;
        letter-spacing: 2px; padding: 6px 16px; min-height: 0; font-size: {px(12)};
    }}
    QLineEdit {{
        background: {field}; border: 1px solid {s.edge}; border-radius: 12px; padding: 9px 12px;
        selection-background-color: {select};
    }}
    QLineEdit:focus {{ border-color: {s.c1}; }}
    QTableWidget {{
        background: transparent; alternate-background-color: {_rgba(s.text, 0.035)};
        border: 0; gridline-color: transparent; outline: 0;
        selection-background-color: {select}; selection-color: {s.text};
    }}
    QTableWidget::item {{ padding: 6px 8px; }}
    QHeaderView::section {{
        background: transparent; color: {s.muted}; border: 0; border-bottom: 1px solid {s.edge};
        padding: 8px; font-size: {px(11)}; font-weight: 600;
    }}
    QHeaderView {{ background: transparent; border: 0; }}
    QTableCornerButton::section {{ background: transparent; border: 0; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {_rgba(s.text, 0.22)}; border-radius: 5px; min-height: 28px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QCheckBox {{ spacing: 10px; min-height: 44px; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {s.muted}; background: {s.glass}; }}
    QCheckBox::indicator:checked {{ background: {s.c2}; border-color: {s.c2}; }}
    QToolTip {{ background: {s.base}; color: {s.text}; border: 1px solid {s.edge}; padding: 6px; }}
    QMenu {{ background: {s.base}; border: 1px solid {s.edge}; padding: 6px; }}
    QMenu::item {{ padding: 8px 18px; border-radius: 8px; }}
    QMenu::item:selected {{ background: {select}; }}
    QMessageBox {{ background: {s.base}; }}
    QMessageBox QPushButton {{ min-width: 90px; }}
    """


def apply_theme(app, skin: Skin | None = None) -> None:
    """App-wide palette + default (Midnight glass) sheet; the window applies the chosen skin on top."""
    from PySide6.QtGui import QColor, QPalette

    s = skin or SKINS[DEFAULT]
    pal = QPalette()
    for role, colour in ((QPalette.ColorRole.Window, s.base), (QPalette.ColorRole.WindowText, s.text),
                         (QPalette.ColorRole.Base, s.base), (QPalette.ColorRole.AlternateBase, s.base),
                         (QPalette.ColorRole.Text, s.text), (QPalette.ColorRole.Button, s.base),
                         (QPalette.ColorRole.ButtonText, s.text), (QPalette.ColorRole.Highlight, s.c2),
                         (QPalette.ColorRole.PlaceholderText, s.muted)):
        pal.setColor(role, QColor(colour))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(s))
