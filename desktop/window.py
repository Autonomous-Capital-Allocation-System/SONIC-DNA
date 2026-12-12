"""Sonic DNA main window: drop a track or project, get a Bitcoin-anchored receipt.

Layout (approved 2026-12-12): a compact "contact card" by default (logo, drop/stamp panel, last
three stamps). Expand (button, "Show all", or dragging the window wider) adds the full stamp list
beside the card. Ten skins; "06" Founders VIP gold (with a shimmer) is for verified Founders only."""

from __future__ import annotations

import datetime as dt
import subprocess
import sys
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

import sonicdna as engine
from desktop import egg, founders, skins, theme, updates
from desktop.logo import HelixMark
from desktop.store import Settings, Store
from desktop.widgets import AppearanceDialog, Shimmer, SkinBackground, line_icon

GOLD_SETTING = "founders_gold"  # legacy (0.2.x): True meant the gold look; now the "06" skin
SKIN_SETTING = "skin"
SCALE_SETTING = "text_scale"
EXPANDED_SETTING = "expanded"
MOTION_SETTING = "reduce_motion"

AUTO_CHECK_MS = 30 * 60 * 1000
CARD_WIDTH = 440
EXPANDED_SIZE = (1240, 800)
COMPACT_SIZE = (460, 800)
EXPAND_AT, COLLAPSE_BELOW = 980, 880  # dragging the window wider/narrower switches the view
RECENT = 3

STATUS = {  # status -> (table text, short text, colour key)
    "pending": ("Waiting for Bitcoin", "Waiting", "amber"),
    "confirmed": ("Proven", "Proven", "green"),
    "unreachable": ("In Bitcoin, explorers offline", "Explorers offline", "blue"),
    "changed": ("Files changed since stamp", "Changed", "red"),
    "tampered": ("Receipt edited: proof invalid", "Invalid", "red"),
    "bad_block": ("Bitcoin check FAILED", "Check failed", "red"),
    "missing": ("Receipt file missing", "Missing", "muted"),
}


class Worker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, fn: Callable, parent=None) -> None:
        super().__init__(parent)
        self.fn = fn

    def run(self) -> None:
        try:
            self.succeeded.emit(self.fn(self.progress.emit))
        except engine.StampError as e:
            self.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(f"{type(e).__name__}: {e}")


class DropZone(QFrame):
    """The glass stamp panel. The whole window also accepts drops (see MainWindow.dropEvent)."""

    dropped = Signal(list)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("glass")
        self.setAcceptDrops(True)

    def set_hover(self, on: bool) -> None:
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self.set_hover(True)

    def dragLeaveEvent(self, event) -> None:
        self.set_hover(False)

    def dropEvent(self, event) -> None:
        self.set_hover(False)
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.dropped.emit(paths)


def _local_time(utc_text: str | None) -> str:
    if not utc_text:
        return ""
    try:
        t = dt.datetime.strptime(utc_text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        return t.astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return utc_text


def style_title_bar(widget: QWidget, skin: skins.Skin) -> bool:
    """Windows: dark/light title bar to match the skin (Windows 10 20H1+), and on Windows 11 the
    caption takes the skin's base colour. No-op elsewhere; never raises."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        hwnd = int(widget.winId())
        dwm = ctypes.windll.dwmapi
        dark = ctypes.c_int(0 if skin.light else 1)
        ok = dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark)) == 0  # IMMERSIVE_DARK_MODE
        if not ok:  # Windows 10 before 20H1 used attribute 19
            ok = dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark), ctypes.sizeof(dark)) == 0
        c = QColor(skin.base)
        for attr, value in ((35, c), (36, QColor(skin.text))):  # CAPTION_COLOR, TEXT_COLOR (Windows 11 only)
            colorref = ctypes.c_uint(value.red() | (value.green() << 8) | (value.blue() << 16))
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(colorref), ctypes.sizeof(colorref))
        return ok
    except Exception:  # noqa: BLE001 (cosmetic only)
        return False


def _rgba(hex_colour: str, alpha: float) -> str:
    c = QColor(hex_colour)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


class Card(QWidget):
    """The card column; keeps the VIP shimmer overlay sized to it."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.shimmer = Shimmer(self)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.shimmer.setGeometry(self.rect())


class MainWindow(QMainWindow):
    def __init__(self, store: Store | None = None, synchronous: bool = False) -> None:
        super().__init__()
        self.store = store or Store()
        self.settings = Settings(self.store.path.parent / "settings.json")
        self.synchronous = synchronous  # tests run work inline instead of on threads
        self._queue: list[Path] = []
        self._worker: Worker | None = None
        self._busy = False
        self._switching = False
        self._helix_counter = egg.ClickCounter()
        self.founder_number: int | None = None
        self.skin_id = skins.DEFAULT
        self.expanded = bool(self.settings.get(EXPANDED_SETTING, False))
        self.setWindowTitle("Sonic DNA - ACAS Tools")
        self.setAcceptDrops(True)
        self._build()
        self._show_founder(founders.load_saved(self.store.path.parent))
        self.set_expanded(self.expanded, resize=False, save=False)
        self.refresh()
        self.update_status_text = ""
        self.update_ready: tuple[updates.Update, Path] | None = None
        self._update_worker: Worker | None = None
        self._settings_dialog: AppearanceDialog | None = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.check_pending(auto=True))
        if not synchronous:
            if updates.auto_check_enabled() and updates.auto_check_due():
                QTimer.singleShot(4000, lambda: self.check_for_updates(manual=False))
            self.timer.start(AUTO_CHECK_MS)
            if self.store.awaiting_bitcoin():
                QTimer.singleShot(1500, lambda: self.check_pending(auto=True))

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        self.bg = SkinBackground()
        outer = QHBoxLayout(self.bg)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- the card
        self.card = Card()
        card_lay = QVBoxLayout(self.card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body_w = QWidget(objectName="cardBody")
        body = QVBoxLayout(body_w)
        body.setContentsMargins(24, 16, 24, 12)
        body.setSpacing(10)
        scroll.setWidget(body_w)
        card_lay.addWidget(scroll)
        self.card.shimmer.raise_()

        top = QHBoxLayout()
        self.btn_settings = QPushButton(objectName="icon")
        self.btn_settings.setFixedSize(44, 44)
        self.btn_settings.setToolTip("Settings: skins, text size, window")
        self.btn_settings.setAccessibleName("Settings")
        self.btn_settings.clicked.connect(self.open_settings)
        self.founder_load = QPushButton("Founders pass", objectName="link")
        self.founder_load.setToolTip("ACAS Founder? Load your .acasperk file to show your badge.")
        self.founder_load.clicked.connect(self._pick_founders_pass)
        self.btn_expand = QPushButton(objectName="icon")
        self.btn_expand.setFixedSize(44, 44)
        self.btn_expand.clicked.connect(lambda: self.set_expanded(not self.expanded))
        top.addWidget(self.btn_settings)
        top.addStretch(1)
        top.addWidget(self.founder_load)
        top.addStretch(1)
        top.addWidget(self.btn_expand)
        body.addLayout(top)

        self.helix = HelixMark(112)
        self.helix.clicked.connect(self._helix_clicked)
        body.addWidget(self.helix, 0, Qt.AlignmentFlag.AlignHCenter)
        wordmark = QLabel("SONIC DNA", objectName="wordmark")
        body.addWidget(wordmark, 0, Qt.AlignmentFlag.AlignHCenter)
        body.addWidget(QLabel("Proof your music existed, anchored in Bitcoin", objectName="tagline"),
                       0, Qt.AlignmentFlag.AlignHCenter)
        self.founder_badge = QPushButton(objectName="founderBadge")
        self.founder_badge.setToolTip("ACAS Founder. Click for the Founders lounge and the Founders VIP skin.")
        self.founder_badge.clicked.connect(self._show_founder_menu)
        body.addWidget(self.founder_badge, 0, Qt.AlignmentFlag.AlignHCenter)

        self.drop = DropZone()
        self.drop.dropped.connect(self.enqueue)
        dz = QVBoxLayout(self.drop)
        dz.setContentsMargins(16, 16, 16, 16)
        dz.setSpacing(8)
        dz.addWidget(QLabel("Drop a bounce, stem, preset or folder", objectName="dropTitle"),
                     alignment=Qt.AlignmentFlag.AlignHCenter)
        sub = QLabel("Your audio never leaves this computer. Only a 32-byte fingerprint is timestamped.",
                     objectName="muted")
        sub.setWordWrap(True)
        sub.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        dz.addWidget(sub)
        self.label_edit = QLineEdit(placeholderText="Label (optional), e.g. Midnight Drive, master v2")
        self.label_edit.setAccessibleName("Label for the next stamp")
        dz.addWidget(self.label_edit)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_file = QPushButton("Choose file and stamp", objectName="primary")
        self.btn_folder = QPushButton("Folder...")
        self.btn_folder.setToolTip("Stamp a whole project folder")
        self.btn_file.clicked.connect(self._pick_file)
        self.btn_folder.clicked.connect(self._pick_folder)
        row.addWidget(self.btn_file, 1)
        row.addWidget(self.btn_folder)
        dz.addLayout(row)
        body.addWidget(self.drop)

        rh = QHBoxLayout()
        rh.addWidget(QLabel("Recent stamps", objectName="section"))
        rh.addStretch(1)
        self.btn_show_all = QPushButton("Show all", objectName="link")
        self.btn_show_all.clicked.connect(lambda: self.set_expanded(True))
        rh.addWidget(self.btn_show_all)
        body.addLayout(rh)
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(8)
        body.addLayout(self.recent_box)
        body.addStretch(1)
        self.status = QLabel("Ready.", objectName="muted")
        self.status.setWordWrap(True)
        body.addWidget(self.status)
        self.btn_update = QPushButton("", objectName="primary")
        self.btn_update.clicked.connect(self.install_update)
        self.btn_update.hide()
        body.addWidget(self.btn_update)
        note = QLabel("Proves when exact files existed, not who made them or who owns the copyright.",
                      objectName="muted")
        note.setWordWrap(True)
        body.addWidget(note)
        outer.addWidget(self.card)

        # ---- the expanded panel
        self.panel = QFrame(objectName="glass")
        self.panel.setMinimumWidth(380)
        pl = QVBoxLayout(self.panel)
        pl.setContentsMargins(20, 18, 20, 16)
        pl.setSpacing(12)
        ph = QHBoxLayout()
        ph.addWidget(QLabel("All stamps", objectName="title"))
        self.counts = QLabel("", objectName="muted")
        ph.addWidget(self.counts)
        ph.addStretch(1)
        self.btn_check = QPushButton("Check for confirmations", objectName="primary")
        self.btn_check.clicked.connect(lambda: self.check_pending(auto=False))
        ph.addWidget(self.btn_check)
        pl.addLayout(ph)

        fr = QHBoxLayout()
        fr.setSpacing(8)
        self.search = QLineEdit(placeholderText="Search by label or item")
        self.search.setAccessibleName("Search stamps")
        self.search.textChanged.connect(lambda _: self._apply_filter())
        fr.addWidget(self.search, 1)
        self.filter = "all"
        self.filter_buttons: dict[str, QPushButton] = {}
        for key, text in (("all", "All"), ("confirmed", "Proven"), ("pending", "Waiting")):
            b = QPushButton(text, objectName="filter")
            b.setCheckable(True)
            b.setChecked(key == "all")
            b.clicked.connect(lambda _=False, k=key: self.set_filter(k))
            self.filter_buttons[key] = b
            fr.addWidget(b)
        pl.addLayout(fr)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Label", "Item", "Files", "Stamped", "Status"])
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.doubleClicked.connect(lambda _: self.verify_selected())
        pl.addWidget(self.table, 1)

        ar = QHBoxLayout()
        ar.setSpacing(8)
        self.btn_verify = QPushButton("Verify selected")
        self.btn_reveal = QPushButton("Show in folder")
        self.btn_import = QPushButton("Add existing receipt...")
        self.btn_remove = QPushButton("Remove from list")
        self.btn_verify.clicked.connect(self.verify_selected)
        self.btn_reveal.clicked.connect(self.reveal_selected)
        self.btn_import.clicked.connect(self._pick_receipt)
        self.btn_remove.clicked.connect(self.remove_selected)
        for b in (self.btn_verify, self.btn_reveal, self.btn_import):
            ar.addWidget(b)
        ar.addStretch(1)
        ar.addWidget(self.btn_remove)
        pl.addLayout(ar)

        self.panel_wrap = QWidget()
        pw = QVBoxLayout(self.panel_wrap)
        pw.setContentsMargins(0, 16, 16, 16)
        pw.addWidget(self.panel)
        outer.addWidget(self.panel_wrap, 1)
        self.setCentralWidget(self.bg)

    # ------------------------------------------------------------------ view: compact / expanded
    def set_expanded(self, on: bool, resize: bool = True, save: bool = True) -> None:
        self._switching = True
        try:
            self.expanded = bool(on)
            self.panel_wrap.setVisible(self.expanded)
            if self.expanded:
                self.card.setFixedWidth(CARD_WIDTH)
                self.setMinimumSize(CARD_WIDTH + 400, 640)
            else:
                self.card.setMinimumWidth(400)
                self.card.setMaximumWidth(16777215)
                self.setMinimumSize(400, 600)
            self.btn_expand.setToolTip("Back to the compact card" if self.expanded else "Expand: show all stamps")
            self.btn_expand.setAccessibleName(self.btn_expand.toolTip())
            self.btn_show_all.setVisible(not self.expanded)
            self._paint_icons()
            if resize:
                w, h = EXPANDED_SIZE if self.expanded else COMPACT_SIZE
                self.resize(w, max(h, self.height()) if self.isVisible() else h)
            if save:
                self.settings.set(EXPANDED_SETTING, self.expanded)
        finally:
            self._switching = False

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._switching or not self.isVisible():
            return
        w = event.size().width()
        if not self.expanded and w >= EXPAND_AT:
            self.set_expanded(True, resize=False)
        elif self.expanded and w < COLLAPSE_BELOW:
            self.set_expanded(False, resize=False)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self.drop.set_hover(True)

    def dragLeaveEvent(self, event) -> None:
        self.drop.set_hover(False)

    def dropEvent(self, event) -> None:
        self.drop.set_hover(False)
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.enqueue(paths)

    # ------------------------------------------------------------------ data -> UI
    @property
    def skin(self) -> skins.Skin:
        return skins.SKINS[self.skin_id]

    def _status_colour(self, status: str) -> str:
        key = STATUS.get(status, (status, status, "muted"))[2]
        return self.skin.muted if key == "muted" else self.skin.status[key]

    def refresh(self) -> None:
        self.table.setRowCount(len(self.store.entries))
        for row, e in enumerate(self.store.entries):
            text = STATUS.get(e["status"], (e["status"],))[0]
            tip = ""
            if e["status"] == "confirmed" and e.get("block_time"):
                when = dt.datetime.fromtimestamp(e["block_time"], dt.timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
                text = f"Proven  |  {when}"
                tip = f"Bitcoin block {e['block_height']}. These exact files existed no later than {when}."
            elif e["status"] == "pending":
                tip = "Usually confirmed 1-6 hours after stamping. The app checks every 30 minutes while open."
            cells = [e.get("label") or "-", e.get("item", ""), str(e.get("files", "")), _local_time(e.get("stamped_utc")), text]
            for col, value in enumerate(cells):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, e["receipt"])
                item.setToolTip(tip or e["receipt"])
                if col == 4:
                    item.setForeground(QColor(self._status_colour(e["status"])))
                self.table.setItem(row, col, item)
        waiting = len(self.store.awaiting_bitcoin())
        proven = sum(e["status"] == "confirmed" for e in self.store.entries)
        n = len(self.store.entries)
        self.counts.setText(f"{n} stamp{'s' if n != 1 else ''}  ·  {proven} proven  ·  {waiting} waiting")
        self._refresh_recent()
        self._apply_filter()
        self._update_buttons()

    def _refresh_recent(self) -> None:
        while self.recent_box.count():
            item = self.recent_box.takeAt(0)
            old = item.widget()
            if old:
                old.hide()  # removed rows must not linger on screen until Qt deletes them
                old.setParent(None)
                old.deleteLater()
        entries = self.store.entries[:RECENT]
        if not entries:
            empty = QLabel("Nothing stamped yet. Your stamps will show up here.", objectName="muted")
            empty.setWordWrap(True)
            self.recent_box.addWidget(empty)
            return
        for e in entries:
            self.recent_box.addWidget(self._recent_row(e))

    def _recent_row(self, e: dict) -> QFrame:
        frame = QFrame(objectName="row")
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(14, 10, 12, 10)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(2)
        name = QLabel(e.get("label") or e.get("item", ""), objectName="rowName")
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        name.setToolTip(e.get("item_path", ""))
        if e["status"] == "confirmed" and e.get("block_height"):
            when = dt.datetime.fromtimestamp(e["block_time"], dt.timezone.utc).astimezone().strftime("%b %d, %H:%M") \
                if e.get("block_time") else ""
            meta = f"Block {e['block_height']}  ·  {when}"
        else:
            files = e.get("files", "")
            meta = f"{files} file{'s' if files != 1 else ''}  ·  stamped {_local_time(e.get('stamped_utc'))}"
        col.addWidget(name)
        col.addWidget(QLabel(meta, objectName="rowMeta"))
        lay.addLayout(col, 1)
        colour = self._status_colour(e["status"])
        pill = QLabel(STATUS.get(e["status"], (e["status"], e["status"]))[1], objectName="pill")
        pill.setStyleSheet(f"QLabel#pill {{ background: {_rgba(colour, 0.16)}; color: {colour}; }}")
        lay.addWidget(pill, 0, Qt.AlignmentFlag.AlignVCenter)
        return frame

    def set_filter(self, key: str) -> None:
        self.filter = key
        for k, b in self.filter_buttons.items():
            b.setChecked(k == key)
        self._apply_filter()

    def _apply_filter(self) -> None:
        q = self.search.text().strip().lower()
        for row, e in enumerate(self.store.entries):
            hay = f"{e.get('label') or ''} {e.get('item', '')}".lower()
            ok = (not q or q in hay) and (
                self.filter == "all" or (self.filter == "confirmed" and e["status"] == "confirmed")
                or (self.filter == "pending" and e["status"] == "pending"))
            self.table.setRowHidden(row, not ok)

    def _selected(self) -> dict | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        return self.store.find(self.table.item(rows[0].row(), 0).data(Qt.ItemDataRole.UserRole))

    def _update_buttons(self) -> None:
        has = self._selected() is not None
        for b in (self.btn_verify, self.btn_reveal, self.btn_remove):
            b.setEnabled(has and not self._busy)
        self.btn_check.setEnabled(bool(self.store.awaiting_bitcoin()) and not self._busy)
        self.btn_import.setEnabled(not self._busy)

    def set_status(self, msg: str) -> None:
        self.status.setText(msg)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_buttons()

    # ------------------------------------------------------------------ work runner
    def _run(self, fn: Callable, ok: Callable, fail: Callable[[str], None]) -> None:
        self._set_busy(True)
        if self.synchronous:
            try:
                result = fn(self.set_status)
            except engine.StampError as e:
                self._set_busy(False)
                fail(str(e))
                return
            self._set_busy(False)
            ok(result)
            return
        w = Worker(fn, self)
        w.progress.connect(self.set_status)
        w.succeeded.connect(lambda r: (self._set_busy(False), ok(r)))
        w.failed.connect(lambda m: (self._set_busy(False), fail(m)))
        w.finished.connect(w.deleteLater)
        self._worker = w
        w.start()

    # ------------------------------------------------------------------ actions
    def _pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file to stamp")
        if path:
            self.enqueue([Path(path)])

    def _pick_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Choose a project folder to stamp")
        if path:
            self.enqueue([Path(path)])

    def _pick_receipt(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add a Sonic DNA receipt", "", "Sonic DNA receipts (*.sonicdna.json)")
        if path:
            self.import_receipt(Path(path))

    def enqueue(self, paths: list[Path]) -> None:
        for p in paths:
            if p.name.endswith((engine.RECEIPT_SUFFIX, engine.PROOF_SUFFIX)):
                self.import_receipt(p)
            else:
                self._queue.append(p)
        self._next()

    def _next(self) -> None:
        if self._busy or not self._queue:
            return
        target = self._queue.pop(0)
        label = self.label_edit.text().strip()
        self._run(lambda progress: engine.stamp_path(target, label, progress=progress),
                  self._stamped, self._stamp_failed)

    def _stamped(self, r: engine.StampResult) -> None:
        self.store.add_stamp(r)
        self.refresh()
        self.table.selectRow(0)
        if not self._queue:
            self.label_edit.clear()
        self.set_status(f"Stamped {r.target.name}: {r.file_count} file(s). "
                        f"Receipt saved next to it. Bitcoin confirmation usually takes 1-6 hours.")
        self._next()

    def _stamp_failed(self, msg: str) -> None:
        self.set_status(f"Could not stamp: {msg}")
        self._next()

    def import_receipt(self, path: Path) -> None:
        try:
            entry = self.store.import_receipt(path)
        except (OSError, ValueError) as e:
            self.set_status(f"Not a Sonic DNA receipt: {e}")
            return
        self.refresh()
        self.set_status(f"Added receipt for {entry['item']}. Checking it ...")
        self._verify(entry, show=False)

    def check_pending(self, auto: bool = False) -> None:
        if self._busy:
            return
        todo = [e["receipt"] for e in self.store.awaiting_bitcoin()]
        if not todo:
            if not auto:
                self.set_status("Nothing is waiting for Bitcoin.")
            return

        def work(progress):
            out = []
            for i, receipt in enumerate(todo, 1):
                progress(f"Checking {i} of {len(todo)} ...")
                try:
                    out.append(engine.check_receipt(Path(receipt)))
                except engine.StampError:
                    out.append(receipt)  # receipt file gone
            return out

        def done(results):
            confirmed = 0
            for r in results:
                if isinstance(r, engine.CheckResult):
                    self.store.apply_check(r)
                    confirmed += r.status == "confirmed"
                else:
                    self.store.mark(r, "missing")
            self.refresh()
            waiting = len(self.store.awaiting_bitcoin())
            self.set_status(f"Checked {len(results)}: {confirmed} newly proven, {waiting} still waiting for Bitcoin.")

        self._run(work, done, lambda m: self.set_status(f"Check failed: {m}"))

    def verify_selected(self) -> None:
        e = self._selected()
        if e and not self._busy:
            self._verify(e, show=True)

    def _verify(self, entry: dict, show: bool) -> None:
        receipt, item_path = Path(entry["receipt"]), Path(entry["item_path"])

        def work(progress):
            progress(f"Verifying {entry['item']} ...")
            return engine.check_receipt(receipt, item_path if item_path.exists() else None)

        def done(res: engine.CheckResult):
            self.store.apply_check(res)
            self.refresh()
            self.set_status(f"{entry['item']}: {STATUS.get(res.status, (res.status,))[0]}.")
            if show:
                self.show_report("\n".join(engine.describe_check(res)))

        def failed(msg: str):
            self.store.mark(receipt, "missing")
            self.refresh()
            self.set_status(msg)

        self._run(work, done, failed)

    def show_report(self, text: str) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("Sonic DNA check")
        box.setText(text)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.exec()

    def reveal_selected(self) -> None:
        e = self._selected()
        if not e:
            return
        target = Path(e["receipt"])
        if sys.platform == "win32" and target.exists():
            subprocess.Popen(["explorer", "/select,", str(target)])
        elif sys.platform == "darwin" and target.exists():
            subprocess.Popen(["open", "-R", str(target)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.parent)))


    # ------------------------------------------------------------ Skins + settings
    @property
    def text_scale(self) -> float:
        v = self.settings.get(SCALE_SETTING, 1.0)
        return v if v in theme.TEXT_SCALES else 1.0

    @property
    def reduce_motion(self) -> bool:
        return bool(self.settings.get(MOTION_SETTING, False))

    @property
    def gold_look(self) -> bool:
        return self.skin_id == skins.FOUNDERS

    def _wanted_skin(self) -> str:
        wanted = self.settings.get(SKIN_SETTING)
        if wanted is None and self.settings.get(GOLD_SETTING):  # 0.2.x Founders gold -> VIP skin
            wanted = skins.FOUNDERS
        return skins.resolve(wanted, self.founder_number is not None)

    def set_skin(self, skin_id: str) -> None:
        if skins.resolve(skin_id, self.founder_number is not None) != skin_id:
            return  # unknown, or the Founders skin without a pass
        self.settings.set(SKIN_SETTING, skin_id)
        self._apply_look()

    def set_text_scale(self, scale: float) -> None:
        if scale in theme.TEXT_SCALES:
            self.settings.set(SCALE_SETTING, scale)
            self._apply_look(force=True)

    def set_reduce_motion(self, on: bool) -> None:
        self.settings.set(MOTION_SETTING, bool(on))
        self._apply_look(force=True)

    def _paint_icons(self) -> None:
        colour = self.skin.text
        self.btn_settings.setIcon(line_icon("gear", colour))
        self.btn_expand.setIcon(line_icon("collapse" if self.expanded else "expand", colour))

    def _apply_look(self, force: bool = False) -> None:
        skin_id = self._wanted_skin()
        if skin_id == self.skin_id and not force and getattr(self, "_look_applied", False):
            return
        self._look_applied = True
        self.skin_id = skin_id
        s = self.skin
        self.setStyleSheet(theme.stylesheet(s, self.text_scale))
        self.bg.set_skin(s)
        self.helix.set_colours(s.gradient, None if s.light else s.c2)
        self._paint_icons()
        self.card.shimmer.set_active(s.founders and not self.reduce_motion and not self.synchronous)
        if not self.synchronous:
            style_title_bar(self, s)
        self.refresh()

    # ------------------------------------------------------------ updates
    def _set_update_status(self, text: str) -> None:
        self.update_status_text = text
        if self._settings_dialog is not None:
            self._settings_dialog.set_update_status(text)

    def check_for_updates(self, manual: bool = True) -> None:
        """Check the signed feed; if there is a newer version, download + verify it in the
        background, then offer "Restart to update". Never installs without a click."""
        if self.update_ready is not None:
            self._set_update_status(f"Version {self.update_ready[0].version} is ready to install.")
            return
        if self._update_worker is not None:
            return
        self._set_update_status("Checking for updates...")

        def work(progress):
            try:
                found = updates.check()
            finally:
                updates.mark_checked()
            if found is None:
                return None
            progress(f"Downloading Sonic DNA {found.version}...")
            return found, updates.download(found)

        def done(result):
            self._update_worker = None
            if result is None:
                self._set_update_status(f"You have the latest version ({engine.VERSION}).")
                return
            self.update_ready = result
            version = result[0].version
            self._set_update_status(f"Version {version} is downloaded and checked.")
            self.btn_update.setText(f"Restart to update to {version}" if sys.platform == "win32"
                                    else f"Install update {version}")
            self.btn_update.show()

        def failed(msg: str):
            self._update_worker = None
            self._set_update_status(f"Update check failed: {msg}" if manual else "")

        if self.synchronous:
            try:
                result = work(lambda m: None)
            except Exception as e:  # noqa: BLE001
                failed(str(e))
                return
            done(result)
            return
        w = Worker(work, self)
        w.progress.connect(self._set_update_status)
        w.succeeded.connect(done)
        w.failed.connect(failed)
        w.finished.connect(w.deleteLater)
        self._update_worker = w
        w.start()

    def install_update(self) -> None:
        if self.update_ready is None:
            return
        update, installer = self.update_ready
        if not updates.can_install(installer):
            self.show_report(f"This copy of Sonic DNA can't install updates itself.\n\n"
                             f"The verified installer for {update.version} is here:\n{installer}")
            return
        try:
            updates.install_and_restart(installer)
        except updates.UpdateError as e:
            self.show_report(str(e))
            return
        QApplication.instance().quit()

    def open_settings(self) -> AppearanceDialog:
        dlg = AppearanceDialog(self.skin_id, self.text_scale, self.expanded, self.reduce_motion,
                               self.founder_number is not None, self,
                               auto_update=updates.auto_check_enabled(), update_status=self.update_status_text)
        self._settings_dialog = dlg
        dlg.finished.connect(lambda _r: setattr(self, "_settings_dialog", None))
        dlg.auto_update_chosen.connect(updates.set_auto_check_enabled)
        dlg.check_updates.connect(lambda: self.check_for_updates(manual=True))
        dlg.set_skin(self.skin)
        if not self.synchronous:
            style_title_bar(dlg, self.skin)
        dlg.skin_chosen.connect(lambda sid: (self.set_skin(sid), dlg.set_skin(self.skin),
                                             None if self.synchronous else style_title_bar(dlg, self.skin)))
        dlg.scale_chosen.connect(self.set_text_scale)
        dlg.expanded_chosen.connect(lambda on: self.set_expanded(on))
        dlg.motion_chosen.connect(self.set_reduce_motion)
        dlg.load_pass.connect(lambda: (dlg.accept(), self._pick_founders_pass()))
        if not self.synchronous:
            dlg.open()
        return dlg

    # ------------------------------------------------------------ Founders
    def _show_founder(self, number: int | None) -> None:
        self.founder_number = number
        self.founder_badge.setVisible(number is not None)
        self.founder_load.setVisible(number is None)
        if number is not None:
            self.founder_badge.setText(founders.badge_text(number))
        self._apply_look()

    def founder_menu(self) -> QMenu:
        """The badge's menu (verified Founders only): lounge link + VIP skin toggle."""
        menu = QMenu(self)
        lounge = menu.addAction("Open Founders lounge")
        lounge.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(founders.LOUNGE_URL)))
        gold = menu.addAction("Founders VIP skin off" if self.gold_look else "Founders VIP skin on")
        gold.triggered.connect(lambda: self.set_gold_look(not self.gold_look))
        return menu

    def _show_founder_menu(self) -> None:
        if self.founder_number is None:
            return
        menu = self.founder_menu()
        menu.popup(self.founder_badge.mapToGlobal(self.founder_badge.rect().bottomLeft()))

    def set_gold_look(self, on: bool) -> None:
        """Founders VIP skin on/off (off returns to the skin used before, else the default)."""
        if self.founder_number is None:
            return
        if on:
            if not self.gold_look:
                self.settings.set("skin_before_vip", self.skin_id)
            self.settings.set(SKIN_SETTING, skins.FOUNDERS)
        else:
            back = self.settings.get("skin_before_vip", skins.DEFAULT)
            self.settings.set(SKIN_SETTING, back if back in skins.PUBLIC else skins.DEFAULT)
        self.settings.set(GOLD_SETTING, bool(on))
        self._apply_look()
        self.set_status("Founders VIP skin on. Thank you for being here early." if on else "Founders VIP skin off.")

    def load_founders_pass(self, path: Path) -> int | None:
        number = founders.install(path)
        if number is None:
            self.set_status("That file is not a valid ACAS Founders pass.")
        else:
            self._show_founder(number)
            self.set_status(f"Welcome, Founder #{number:04d}. The Founders VIP skin is unlocked in Settings.")
        return number

    def _pick_founders_pass(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Load your ACAS Founders pass", str(Path.home()),
                                           "ACAS pass (*.acasperk);;All files (*)")
        if f:
            self.load_founders_pass(Path(f))

    # ------------------------------------------------------------ Genesis
    def _helix_clicked(self) -> None:
        if self._helix_counter.click():
            self.reveal_helix()

    def reveal_helix(self) -> str | None:
        """The strand remembers what you play: the egg needs at least one stamp first."""
        code = egg.code()
        if code is None:
            return None
        if not self.store.entries:
            self.set_status("The strand is empty. Stamp something first.")
            return None
        box = QMessageBox(self)
        box.setWindowTitle("You found something")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(
            "<b>ACAS Genesis artifact: The Helix</b><br><br>"
            f"Your code: <span style='font-family:Consolas,monospace;font-size:16px'>{code}</span><br><br>"
            f"Claim it at <a href='{egg.CLAIM_URL}'>{egg.CLAIM_URL.removeprefix('https://')}</a> "
            "for a numbered Helix and an ACAS Founders pass. Only 250 exist.")
        copy = box.addButton("Copy code", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(code))
        if self.synchronous:
            self.last_egg_dialog = box
        else:
            box.open()
        return code

    def remove_selected(self) -> None:
        e = self._selected()
        if e:
            self.store.remove(e["receipt"])
            self.refresh()
            self.set_status("Removed from the list. The receipt and proof files were not deleted.")
