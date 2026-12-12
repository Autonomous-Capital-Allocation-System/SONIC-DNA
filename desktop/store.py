"""The app's history list: which receipts exist and their last known status.

The receipts and .ots proofs themselves live next to the stamped files; this list only
remembers where they are, so deleting it never loses evidence."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

import sonicdna as engine


def data_dir() -> Path:
    override = os.environ.get("SONICDNA_DATA_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "ACAS Tools" / "Sonic DNA"


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else data_dir() / "history.json"
        self.entries: list[dict] = []
        if self.path.exists():
            try:
                self.entries = json.loads(self.path.read_text(encoding="utf-8")).get("entries", [])
            except (ValueError, OSError):
                backup = self.path.with_name(self.path.name + ".corrupt")
                os.replace(self.path, backup)  # keep it for inspection, start clean

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps({"version": 1, "entries": self.entries}, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def find(self, receipt: str | Path) -> dict | None:
        key = str(Path(receipt))
        return next((e for e in self.entries if e["receipt"] == key), None)

    def add_stamp(self, r: engine.StampResult) -> dict:
        entry = {
            "receipt": str(r.receipt), "label": r.label, "item": r.target.name, "item_path": str(r.target),
            "files": r.file_count, "bytes": r.total_bytes, "stamped_utc": r.created_utc,
            "status": "pending", "block_height": None, "block_time": None, "checked_utc": _now(),
        }
        self.entries.insert(0, entry)
        self.save()
        return entry

    def import_receipt(self, receipt: Path) -> dict:
        receipt, _ = engine.receipt_paths(Path(receipt).resolve())
        existing = self.find(receipt)
        if existing:
            return existing
        m = json.loads(receipt.read_bytes())
        entry = {
            "receipt": str(receipt), "label": m.get("label", ""), "item": m.get("target", ""),
            "item_path": str(receipt.parent / m.get("target", "")), "files": m.get("file_count", 0),
            "bytes": m.get("total_bytes", 0), "stamped_utc": m.get("created_utc", ""),
            "status": "pending", "block_height": None, "block_time": None, "checked_utc": None,
        }
        self.entries.insert(0, entry)
        self.entries.sort(key=lambda e: e.get("stamped_utc") or "", reverse=True)
        self.save()
        return entry

    def apply_check(self, res: engine.CheckResult) -> None:
        e = self.find(res.receipt)
        if not e:
            return
        e.update(status=res.status, block_height=res.block_height, block_time=res.block_time, checked_utc=_now())
        self.save()

    def mark(self, receipt: str | Path, status: str) -> None:
        e = self.find(receipt)
        if e:
            e.update(status=status, checked_utc=_now())
            self.save()

    def remove(self, receipt: str | Path) -> None:
        self.entries = [e for e in self.entries if e["receipt"] != str(Path(receipt))]
        self.save()

    def awaiting_bitcoin(self) -> list[dict]:
        return [e for e in self.entries if e["status"] in ("pending", "unreachable")]


class Settings:
    """Small app preferences (e.g. the Founders gold look), kept next to the history list.
    Never written into receipts."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.values: dict = {}
        try:
            if self.path.exists():
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                self.values = loaded if isinstance(loaded, dict) else {}
        except (ValueError, OSError):
            self.values = {}

    def get(self, key: str, default=None):
        return self.values.get(key, default)

    def set(self, key: str, value) -> None:
        self.values[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.values, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
