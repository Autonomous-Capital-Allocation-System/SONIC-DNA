"""Sonic DNA visual tokens: the ACAS Tools dark shell (same shapes as SURFACE) with a
DNA-teal primary accent and the family blue as secondary. Verified ACAS Founders can switch
to the "Founders gold" accent; teal stays the default for everyone."""

from __future__ import annotations

import sys

COLORS = {
    "background": "#06080c",
    "surface": "#0d1218",
    "surface_alt": "#131b23",
    "border": "#1f2c38",
    "text": "#eef6f8",
    "muted": "#93a4b0",
    "accent": "#2ee6c5",
    "accent_deep": "#139c8f",
    "blue": "#4fb3ff",
    "amber": "#ffb347",
    "green": "#4ade80",
    "red": "#ff5c7a",
    "popup": "#0f151c",
    "popup_selected": "#163a3a",
    "disabled": "#4f5f6b",
}

# Founders gold: only the accent family changes, the dark shell and status colours stay.
GOLD = {
    "accent": "#e8b04a",
    "accent_deep": "#c8922f",
    "blue": "#ffd27a",
    "popup_selected": "#3a2f16",
}


def colors(gold: bool = False) -> dict:
    return {**COLORS, **GOLD} if gold else dict(COLORS)


def _rgb(hex_colour: str) -> str:
    h = hex_colour.lstrip("#")
    return ", ".join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4))


def _font() -> str:
    base = "Avenir Next" if sys.platform == "darwin" else "Segoe UI" if sys.platform == "win32" else "Noto Sans"
    return f"'{base}'"


def stylesheet(gold: bool = False) -> str:
    c = colors(gold)
    a = _rgb(c["accent"])
    grad = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['accent_deep']}, stop:0.6 {c['accent']}, stop:1 {c['blue']})"
    return f"""
    * {{ font-family: {_font()}; color: {c['text']}; font-size: 13px; }}
    QMainWindow, QWidget#root {{ background: {c['background']}; }}
    QLabel {{ background: transparent; }}
    QLabel#brand {{ font-size: 22px; font-weight: 800; letter-spacing: 5px; color: {c['accent']}; }}
    QLabel#brandSub {{ font-size: 12px; color: {c['muted']}; letter-spacing: 1px; }}
    QLabel#section {{ font-size: 15px; font-weight: 650; }}
    QLabel#muted {{ color: {c['muted']}; }}
    QLabel#dropTitle {{ font-size: 18px; font-weight: 700; }}
    QFrame#dropZone {{
        background: {c['surface']}; border: 2px dashed {c['border']}; border-radius: 18px;
    }}
    QFrame#dropZone[hover="true"] {{ border-color: {c['accent']}; background: {c['surface_alt']}; }}
    QFrame#statusBar {{ background: {c['surface']}; border-top: 1px solid {c['border']}; }}
    QPushButton {{
        background: rgba(255, 255, 255, 0.035); border: 1px solid {c['border']};
        border-radius: 12px; padding: 9px 16px;
    }}
    QPushButton:hover {{ background: rgba({a}, 0.10); border-color: {c['accent']}; color: white; }}
    QPushButton:pressed {{ background: rgba({a}, 0.18); }}
    QPushButton:disabled {{ color: {c['disabled']}; border-color: #17212a; background: transparent; }}
    QPushButton#primary {{ background: {grad}; border: 0; color: #031312; font-weight: 700; padding: 10px 18px; }}
    QPushButton#primary:disabled {{ background: {c['surface_alt']}; color: {c['disabled']}; }}
    QLineEdit {{
        background: {c['popup']}; border: 1px solid {c['border']}; border-radius: 11px; padding: 8px 11px;
        selection-background-color: {c['popup_selected']};
    }}
    QLineEdit:focus {{ border-color: {c['accent']}; }}
    QTableWidget {{
        background: {c['surface']}; alternate-background-color: {c['surface_alt']};
        border: 1px solid {c['border']}; border-radius: 14px; gridline-color: transparent;
        selection-background-color: {c['popup_selected']}; selection-color: white; outline: 0;
    }}
    QTableWidget::item {{ padding: 6px 8px; }}
    QHeaderView::section {{
        background: {c['surface_alt']}; color: {c['muted']}; border: 0;
        border-bottom: 1px solid {c['border']}; padding: 8px; font-size: 11px; text-transform: uppercase;
    }}
    QTableCornerButton::section {{ background: {c['surface_alt']}; border: 0; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: #22313d; border-radius: 5px; min-height: 28px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QToolTip {{ background: {c['popup']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 6px; }}
    QMessageBox {{ background: {c['surface']}; }}
    QMessageBox QPushButton {{ min-width: 90px; }}
    """


def apply_theme(app, gold: bool = False) -> None:
    from PySide6.QtGui import QColor, QPalette

    c = colors(gold)
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(c["background"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(c["popup"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(c["surface_alt"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(c["surface_alt"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(c["popup_selected"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(gold))
