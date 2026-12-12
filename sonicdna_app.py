"""Sonic DNA desktop app entry point."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from desktop.theme import apply_theme  # noqa: E402
from desktop.window import COMPACT_SIZE, EXPANDED_SIZE, MainWindow  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Sonic DNA")
    app.setOrganizationName("ACAS Tools")
    apply_theme(app)
    icon = Path(__file__).resolve().parent / "assets" / "SonicDNA_logo.png"
    if icon.exists():
        from PySide6.QtGui import QIcon

        app.setWindowIcon(QIcon(str(icon)))
    win = MainWindow()
    win.resize(*(EXPANDED_SIZE if win.expanded else COMPACT_SIZE))
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
