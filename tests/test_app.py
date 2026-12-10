import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

import sonicdna  # noqa: E402
from desktop.store import Store  # noqa: E402
from desktop.window import MainWindow  # noqa: E402
from test_sonicdna import FakeCalendar  # noqa: E402,F401  (the autouse offline fixture lives there too)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    FakeCalendar.submitted = []
    monkeypatch.setattr(sonicdna, "make_calendar", lambda url: FakeCalendar(url))


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "Night Drive"
    (p / "stems").mkdir(parents=True)
    (p / "stems" / "bass.wav").write_bytes(b"RIFF bass")
    (p / "master.wav").write_bytes(b"RIFF master")
    return p


def test_stamp_from_window_records_pending_entry(qapp, project, tmp_path):
    store = Store(tmp_path / "data" / "history.json")
    w = MainWindow(store, synchronous=True)
    w.label_edit.setText("first mix")
    w.enqueue([project])
    assert w.table.rowCount() == 1
    e = store.entries[0]
    assert e["status"] == "pending" and e["label"] == "first mix" and e["files"] == 2
    assert Path(e["receipt"]).exists() and Path(e["receipt"] + ".ots").exists()
    assert w.table.item(0, 4).text() == "Waiting for Bitcoin"
    assert w.label_edit.text() == ""  # cleared after the queue empties
    # history survives a restart
    assert Store(store.path).entries[0]["receipt"] == e["receipt"]


def test_verify_flags_changed_files(qapp, project, tmp_path):
    store = Store(tmp_path / "h.json")
    w = MainWindow(store, synchronous=True)
    w.enqueue([project])
    reports = []
    w.show_report = reports.append
    (project / "master.wav").write_bytes(b"RIFF master EDITED")
    w.table.selectRow(0)
    w.verify_selected()
    assert store.entries[0]["status"] == "changed"
    assert "changed: master.wav" in reports[0]


def test_check_pending_keeps_waiting_until_bitcoin(qapp, project, tmp_path):
    store = Store(tmp_path / "h.json")
    w = MainWindow(store, synchronous=True)
    w.enqueue([project])
    w.check_pending(auto=False)
    assert store.entries[0]["status"] == "pending"
    assert "still waiting" in w.status.text()


def test_dropping_a_receipt_imports_it_once(qapp, project, tmp_path):
    assert sonicdna.main(["stamp", str(project), "--out", str(tmp_path)]) == 0
    receipt = next(tmp_path.glob("*" + sonicdna.RECEIPT_SUFFIX))
    store = Store(tmp_path / "h.json")
    w = MainWindow(store, synchronous=True)
    w.enqueue([receipt])
    w.enqueue([Path(str(receipt) + ".ots")])
    assert len(store.entries) == 1 and store.entries[0]["item"] == "Night Drive"


def test_remove_keeps_evidence_files(qapp, project, tmp_path):
    store = Store(tmp_path / "h.json")
    w = MainWindow(store, synchronous=True)
    w.enqueue([project])
    receipt = Path(store.entries[0]["receipt"])
    w.table.selectRow(0)
    w.remove_selected()
    assert store.entries == [] and receipt.exists()


def test_corrupt_history_is_set_aside(tmp_path):
    p = tmp_path / "history.json"
    p.write_text("{not json")
    s = Store(p)
    assert s.entries == [] and (tmp_path / "history.json.corrupt").exists()
