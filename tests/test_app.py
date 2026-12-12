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


def test_card_view_expands_and_remembers(qapp, project, tmp_path):
    store = Store(tmp_path / "data" / "h.json")
    w = MainWindow(store, synchronous=True)
    assert not w.expanded and w.panel_wrap.isHidden()
    w.enqueue([project])
    assert w.recent_box.count() == 1  # the new stamp shows on the card
    w.btn_show_all.click()
    assert w.expanded and not w.panel_wrap.isHidden()
    assert MainWindow(store, synchronous=True).expanded
    w.set_expanded(False)
    assert not MainWindow(store, synchronous=True).expanded


def test_skins_text_size_and_filters(qapp, project, tmp_path):
    from desktop import skins

    store = Store(tmp_path / "data" / "h.json")
    w = MainWindow(store, synchronous=True)
    assert w.skin_id == skins.DEFAULT == "02"
    for sid in skins.PUBLIC:
        w.set_skin(sid)
        assert w.skin_id == sid and skins.SKINS[sid].c2 in w.styleSheet()
    w.set_skin("nope")
    assert w.skin_id == skins.PUBLIC[-1]
    w.set_text_scale(1.5)
    assert "font-size: 20px" in w.styleSheet()  # 13px body text at 150%
    dlg = w.open_settings()
    assert dlg.tiles["06"].locked and not dlg.tiles["06"].isEnabled()
    w.enqueue([project])
    w.set_filter("confirmed")
    assert w.table.isRowHidden(0)
    w.set_filter("pending")
    assert not w.table.isRowHidden(0)
    w.search.setText("zzz")
    assert w.table.isRowHidden(0)
    w2 = MainWindow(store, synchronous=True)
    assert w2.text_scale == 1.5 and w2.skin_id == skins.PUBLIC[-1]


def test_title_bar_styling_never_raises(qapp, tmp_path):
    from desktop import skins
    from desktop.window import style_title_bar

    w = MainWindow(Store(tmp_path / "h.json"), synchronous=True)
    for sid in ("02", "10"):
        assert style_title_bar(w, skins.SKINS[sid]) in (True, False)
