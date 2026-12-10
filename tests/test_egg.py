import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from desktop import egg  # noqa: E402
from desktop.store import Store  # noqa: E402
from desktop.window import MainWindow  # noqa: E402

FAKE = "GEN-ABCD-EFGH-JKLM"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def planted(monkeypatch):
    mod = types.ModuleType("desktop._egg")
    mod.DATA = list(egg.scramble(FAKE.encode()))
    monkeypatch.setitem(sys.modules, "desktop._egg", mod)


def test_dev_checkout_has_no_egg_and_no_code_in_git():
    assert not (ROOT / "desktop" / "_egg.py").exists() or "_egg.py" in (ROOT / ".gitignore").read_text()
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout
    assert "desktop/_egg.py" not in tracked


def test_scramble_round_trips_and_hides_the_text(planted):
    assert egg.code() == FAKE
    assert FAKE.encode() not in egg.scramble(FAKE.encode())


def test_seven_quick_clicks_needed():
    t = [0.0]
    c = egg.ClickCounter(clock=lambda: t[0])
    for _ in range(6):
        assert not c.click()
        t[0] += 0.2
    assert c.click()
    t[0] += 10
    assert not any(c.click() for _ in range(6))  # resets after a reveal


def test_slow_clicks_never_reveal():
    t = [0.0]
    c = egg.ClickCounter(clock=lambda: t[0])
    results = []
    for _ in range(20):
        results.append(c.click())
        t[0] += 0.6  # 7 clicks span 3.6s > 3s window
    assert not any(results)


def test_egg_needs_a_stamp_first(qapp, planted, tmp_path):
    w = MainWindow(Store(tmp_path / "h.json"), synchronous=True)
    assert w.reveal_helix() is None
    assert "Stamp something first" in w.status.text()
    w.store.entries.append({"receipt": "x"})
    assert w.reveal_helix() == FAKE
    assert FAKE in w.last_egg_dialog.text() and "genesis.acasintelligence.com" in w.last_egg_dialog.text()


def test_logo_clicks_trigger_reveal(qapp, planted, tmp_path):
    w = MainWindow(Store(tmp_path / "h.json"), synchronous=True)
    w.store.entries.append({"receipt": "x"})
    for _ in range(egg.CLICKS_NEEDED):
        w.helix.clicked.emit()
    assert FAKE in w.last_egg_dialog.text()


def test_build_without_secret_has_no_egg(qapp, tmp_path, monkeypatch):
    monkeypatch.delitem(sys.modules, "desktop._egg", raising=False)
    if (ROOT / "desktop" / "_egg.py").exists():
        pytest.skip("a local _egg.py exists")
    w = MainWindow(Store(tmp_path / "h.json"), synchronous=True)
    w.store.entries.append({"receipt": "x"})
    assert w.reveal_helix() is None


def test_embed_script_validates_and_writes(tmp_path):
    env = {**os.environ, "GENESIS_HELIX_CODE": "not-a-code"}
    r = subprocess.run([sys.executable, "scripts/embed_egg.py"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode != 0
    env.pop("GENESIS_HELIX_CODE")
    r = subprocess.run([sys.executable, "scripts/embed_egg.py"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "without the egg" in r.stdout
