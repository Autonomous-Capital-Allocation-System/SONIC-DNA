"""Sonic DNA main window: drop a track or project, get a Bitcoin-anchored receipt."""

from __future__ import annotations

import datetime as dt
import subprocess
import sys
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import sonicdna as engine
from desktop import egg, founders, theme
from desktop.store import Settings, Store
from desktop.theme import COLORS

GOLD_SETTING = "founders_gold"

AUTO_CHECK_MS = 30 * 60 * 1000

STATUS = {  # status -> (short text, colour key)
    "pending": ("Waiting for Bitcoin", "amber"),
    "confirmed": ("Proven", "green"),
    "unreachable": ("In Bitcoin, explorers offline", "blue"),
    "changed": ("Files changed since stamp", "red"),
    "tampered": ("Receipt edited: proof invalid", "red"),
    "bad_block": ("Bitcoin check FAILED", "red"),
    "missing": ("Receipt file missing", "muted"),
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
    dropped = Signal(list)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)

    def _hover(self, on: bool) -> None:
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self._hover(True)

    def dragLeaveEvent(self, event) -> None:
        self._hover(False)

    def dropEvent(self, event) -> None:
        self._hover(False)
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


class HelixLogo(QLabel):
    clicked = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        logo = Path(__file__).resolve().parent.parent / "assets" / "SonicDNA_logo.png"
        pix = QPixmap(str(logo)) if logo.exists() else QPixmap()
        if pix.isNull():
            self.setText("🧬")
        else:
            self.setPixmap(pix.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))
        self.setFixedSize(48, 48)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, store: Store | None = None, synchronous: bool = False) -> None:
        super().__init__()
        self.store = store or Store()
        self.settings = Settings(self.store.path.parent / "settings.json")
        self.gold_look = False
        self.synchronous = synchronous  # tests run work inline instead of on threads
        self._queue: list[Path] = []
        self._worker: Worker | None = None
        self._busy = False
        self._helix_counter = egg.ClickCounter()
        self.setWindowTitle("Sonic DNA - ACAS Tools")
        self._build()
        self.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.check_pending(auto=True))
        if not synchronous:
            self.timer.start(AUTO_CHECK_MS)
            if self.store.awaiting_bitcoin():
                QTimer.singleShot(1500, lambda: self.check_pending(auto=True))

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        root = QWidget(objectName="root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QVBoxLayout()
        body.setContentsMargins(28, 24, 28, 18)
        body.setSpacing(16)
        outer.addLayout(body, 1)

        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(QLabel("SONIC DNA", objectName="brand"))
        head.addWidget(QLabel("by ACAS Tools  |  proof your music existed, anchored in Bitcoin", objectName="brandSub"))
        top = QHBoxLayout()
        top.setSpacing(14)
        self.helix = HelixLogo()
        self.helix.clicked.connect(self._helix_clicked)
        top.addWidget(self.helix, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addLayout(head, 1)
        self.founder_badge = QPushButton(objectName="founderBadge")
        self.founder_badge.setToolTip("ACAS Founder. Click for the Founders lounge and the Founders gold look.")
        self.founder_badge.clicked.connect(self._show_founder_menu)
        self.founder_badge.setStyleSheet(
            "QPushButton#founderBadge { color: #1a1205; font-weight: 800; letter-spacing: 2px; border: 0;"
            " border-radius: 12px; padding: 6px 14px;"
            " background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #c9902a, stop:1 #ffc65c); }")
        self.founder_load = QPushButton("Founders pass...")
        self.founder_load.setToolTip("ACAS Founder? Load your .acasperk file to show your badge.")
        self.founder_load.clicked.connect(self._pick_founders_pass)
        top.addWidget(self.founder_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.founder_load, 0, Qt.AlignmentFlag.AlignVCenter)
        body.addLayout(top)
        self._show_founder(founders.load_saved(self.store.path.parent))

        self.drop = DropZone()
        self.drop.dropped.connect(self.enqueue)
        dz = QVBoxLayout(self.drop)
        dz.setContentsMargins(28, 26, 28, 24)
        dz.setSpacing(10)
        dz.addWidget(QLabel("Drop a track, stem, preset or whole project folder here", objectName="dropTitle"),
                     alignment=Qt.AlignmentFlag.AlignHCenter)
        dz.addWidget(QLabel("Your audio never leaves this computer. Only a 32-byte fingerprint is sent to be timestamped.",
                            objectName="muted"), alignment=Qt.AlignmentFlag.AlignHCenter)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.label_edit = QLineEdit(placeholderText="Label (optional), e.g. Midnight Drive - mixdown v3")
        self.btn_file = QPushButton("Choose file...")
        self.btn_folder = QPushButton("Choose folder...")
        self.btn_file.clicked.connect(self._pick_file)
        self.btn_folder.clicked.connect(self._pick_folder)
        row.addWidget(self.label_edit, 1)
        row.addWidget(self.btn_file)
        row.addWidget(self.btn_folder)
        dz.addSpacing(6)
        dz.addLayout(row)
        body.addWidget(self.drop)

        hist_head = QHBoxLayout()
        hist_head.addWidget(QLabel("Your stamps", objectName="section"))
        hist_head.addStretch(1)
        self.btn_check = QPushButton("Check for confirmations", objectName="primary")
        self.btn_verify = QPushButton("Verify selected")
        self.btn_reveal = QPushButton("Show in folder")
        self.btn_import = QPushButton("Add existing receipt...")
        self.btn_remove = QPushButton("Remove from list")
        self.btn_check.clicked.connect(lambda: self.check_pending(auto=False))
        self.btn_verify.clicked.connect(self.verify_selected)
        self.btn_reveal.clicked.connect(self.reveal_selected)
        self.btn_import.clicked.connect(self._pick_receipt)
        self.btn_remove.clicked.connect(self.remove_selected)
        for b in (self.btn_import, self.btn_remove, self.btn_reveal, self.btn_verify, self.btn_check):
            hist_head.addWidget(b)
        body.addLayout(hist_head)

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
        body.addWidget(self.table, 1)

        body.addWidget(QLabel("Sonic DNA proves when exact files existed. It does not prove who made them or who owns the copyright.",
                              objectName="muted"))

        bar = QFrame(objectName="statusBar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(28, 8, 28, 8)
        self.status = QLabel("Ready.", objectName="muted")
        bl.addWidget(self.status)
        outer.addWidget(bar)
        self.setCentralWidget(root)
        self.setMinimumSize(900, 600)

    def refresh(self) -> None:
        self.table.setRowCount(len(self.store.entries))
        for row, e in enumerate(self.store.entries):
            text, colour = STATUS.get(e["status"], (e["status"], "muted"))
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
                    item.setForeground(QColor(COLORS[colour]))
                self.table.setItem(row, col, item)
        self._update_buttons()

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

    # ------------------------------------------------------------ Founders
    def _show_founder(self, number: int | None) -> None:
        self.founder_number = number
        self.founder_badge.setVisible(number is not None)
        self.founder_load.setVisible(number is None)
        if number is not None:
            self.founder_badge.setText(founders.badge_text(number))
        self._apply_look()

    def founder_menu(self) -> QMenu:
        """The badge's menu (verified Founders only): lounge link + gold look toggle."""
        menu = QMenu(self)
        lounge = menu.addAction("Open Founders lounge")
        lounge.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(founders.LOUNGE_URL)))
        gold = menu.addAction("Founders gold look off" if self.gold_look else "Founders gold look on")
        gold.triggered.connect(lambda: self.set_gold_look(not self.gold_look))
        return menu

    def _show_founder_menu(self) -> None:
        if self.founder_number is None:
            return
        menu = self.founder_menu()
        menu.popup(self.founder_badge.mapToGlobal(self.founder_badge.rect().bottomLeft()))

    def set_gold_look(self, on: bool) -> None:
        if self.founder_number is None:
            return
        self.settings.set(GOLD_SETTING, bool(on))
        self._apply_look()
        self.set_status("Founders gold look on. Thank you for being here early." if on else "Founders gold look off.")

    def _apply_look(self) -> None:
        gold = self.founder_number is not None and bool(self.settings.get(GOLD_SETTING, False))
        if gold == self.gold_look:
            return
        self.gold_look = gold
        # A window-level sheet overrides the app's teal one; clearing it brings teal back.
        self.setStyleSheet(theme.stylesheet(gold=True) if gold else "")

    def load_founders_pass(self, path: Path) -> int | None:
        number = founders.install(path)
        if number is None:
            self.set_status("That file is not a valid ACAS Founders pass.")
        else:
            self._show_founder(number)
            self.set_status(f"Welcome, Founder #{number:04d}.")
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
