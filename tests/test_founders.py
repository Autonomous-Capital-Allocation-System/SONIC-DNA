import base64
import json
import os
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from desktop import founders  # noqa: E402
from desktop.store import Store  # noqa: E402
from desktop.window import MainWindow  # noqa: E402

KEY = Ed25519PrivateKey.generate()
PUB = KEY.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def token(payload: dict, key=KEY) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return b64(body) + "." + b64(key.sign(body))


FOUNDER = {"v": 1, "p": "FOUNDERS", "b": "a@x.io", "t": "founder", "n": 1, "o": "egg:helix", "iss": "2026-12-10",
           "exp": None, "id": "abcd1234"}
ARTIFACT = {**FOUNDER, "p": "GENESIS", "e": "helix"}


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def test_key(monkeypatch):
    monkeypatch.setattr(founders, "GENESIS_PUBLIC_KEY_HEX", PUB)



def test_valid_pass_file_with_artifact_line_gives_the_number(test_key):
    assert founders.founder_number(token(ARTIFACT) + "\n" + token({**FOUNDER, "n": 42}) + "\n") == 42
    assert founders.badge_text(42) == "FOUNDER #0042"


def test_artifact_only_forged_or_junk_is_rejected(test_key):
    assert founders.founder_number(token(ARTIFACT)) is None
    assert founders.founder_number(token(FOUNDER, key=Ed25519PrivateKey.generate())) is None
    body, sig = token(FOUNDER).split(".")
    forged = b64(json.dumps({**FOUNDER, "n": 2}, sort_keys=True, separators=(",", ":")).encode()) + "." + sig
    assert founders.founder_number(forged) is None
    assert founders.founder_number("hello world") is None


def test_real_genesis_key_is_embedded():
    genesis_pub = Path(__file__).resolve().parents[2] / "ACAS-GENESIS" / "perk_ed25519_public.hex"
    if not genesis_pub.exists():
        pytest.skip("ACAS-GENESIS not checked out next to this repo (CI)")
    assert founders.GENESIS_PUBLIC_KEY_HEX == genesis_pub.read_text().strip()


def test_window_shows_badge_after_loading_and_remembers_it(qapp, test_key, tmp_path):
    data = tmp_path / "data"
    w = MainWindow(Store(data / "history.json"), synchronous=True)
    assert w.founder_number is None and w.founder_badge.isHidden() and not w.founder_load.isHidden()
    bad = tmp_path / "bad.acasperk"
    bad.write_text(token(ARTIFACT))
    assert w.load_founders_pass(bad) is None
    assert "not a valid" in w.status.text()
    good = tmp_path / "ACAS-Genesis-helix.acasperk"
    good.write_text(token(ARTIFACT) + "\n" + token(FOUNDER) + "\n")
    assert w.load_founders_pass(good) == 1
    assert w.founder_badge.text() == "FOUNDER #0001" and w.founder_load.isHidden()
    w2 = MainWindow(Store(data / "history.json"), synchronous=True)
    assert w2.founder_number == 1 and not w2.founder_badge.isHidden()


def test_new_pass_installs_to_the_shared_acas_folder(test_key, tmp_path, isolated_founders_dir):
    assert founders.shared_dir() == isolated_founders_dir
    src = tmp_path / "downloaded.acasperk"
    src.write_text(token(FOUNDER) + "\n")
    assert founders.install(src) == 1
    assert (isolated_founders_dir / founders.PASS_FILE).read_text() == src.read_text()
    assert founders.load_saved(tmp_path / "app-data") == 1  # found via the shared folder


def test_shared_location_defaults_per_platform(monkeypatch, tmp_path):
    monkeypatch.delenv("ACAS_FOUNDERS_DIR")
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    d = founders.shared_dir()
    assert d.parts[-2:] == ("ACAS Tools", "Founders")
    if sys.platform == "win32":
        assert d == tmp_path / "Roaming" / "ACAS Tools" / "Founders"
    elif sys.platform == "darwin":
        assert d == Path.home() / "Library" / "Application Support" / "ACAS Tools" / "Founders"


def test_legacy_app_pass_is_migrated_to_shared(test_key, tmp_path, isolated_founders_dir):
    app_data = tmp_path / "app-data"
    app_data.mkdir()
    (app_data / founders.PASS_FILE).write_text(token({**FOUNDER, "n": 7}))
    assert founders.load_saved(app_data) == 7
    assert founders.founder_number((isolated_founders_dir / founders.PASS_FILE).read_text()) == 7
    # the shared pass wins over the legacy copy from then on
    (isolated_founders_dir / founders.PASS_FILE).write_text(token({**FOUNDER, "n": 9}))
    assert founders.load_saved(app_data) == 9


def test_invalid_shared_pass_is_not_overwritten_by_migration(test_key, tmp_path, isolated_founders_dir):
    isolated_founders_dir.mkdir(parents=True)
    (isolated_founders_dir / founders.PASS_FILE).write_text("junk")
    app_data = tmp_path / "app-data"
    app_data.mkdir()
    (app_data / founders.PASS_FILE).write_text(token(FOUNDER))
    assert founders.load_saved(app_data) == 1
    assert (isolated_founders_dir / founders.PASS_FILE).read_text() == "junk"


def test_founders_vip_skin_menu_toggle_and_persistence(qapp, test_key, tmp_path):
    data = tmp_path / "data"
    w = MainWindow(Store(data / "history.json"), synchronous=True)
    w.set_gold_look(True)  # not a Founder yet: ignored
    w.set_skin("06")  # nor can the skin be picked directly
    assert not w.gold_look and w.skin_id == "02" and not (data / "settings.json").exists()
    good = tmp_path / "pass.acasperk"
    good.write_text(token(FOUNDER))
    w.load_founders_pass(good)
    w.set_skin("09")
    labels = [a.text() for a in w.founder_menu().actions()]
    assert labels == ["Open Founders lounge", "Founders VIP skin on"]
    next(a for a in w.founder_menu().actions() if a.text() == "Founders VIP skin on").trigger()
    assert w.gold_look and w.skin_id == "06" and "#a86b12" in w.styleSheet()
    assert [a.text() for a in w.founder_menu().actions()][1] == "Founders VIP skin off"
    # remembered in the app's settings (not in receipts), restored on the next start
    assert json.loads((data / "settings.json").read_text())["skin"] == "06"
    w2 = MainWindow(Store(data / "history.json"), synchronous=True)
    assert w2.gold_look and w2.skin_id == "06"
    w2.set_gold_look(False)  # back to the skin used before
    assert not w2.gold_look and w2.skin_id == "09"
    assert MainWindow(Store(data / "history.json"), synchronous=True).skin_id == "09"


def test_vip_skin_without_a_pass_falls_back_to_default(qapp, tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "settings.json").write_text(json.dumps({"skin": "06", "founders_gold": True}))
    w = MainWindow(Store(data / "history.json"), synchronous=True)
    assert w.founder_number is None and not w.gold_look and w.skin_id == "02"


def test_legacy_gold_setting_becomes_the_vip_skin(qapp, test_key, tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "settings.json").write_text(json.dumps({"founders_gold": True}))
    good = tmp_path / "pass.acasperk"
    good.write_text(token(FOUNDER))
    founders.install(good)
    w = MainWindow(Store(data / "history.json"), synchronous=True)
    assert w.founder_number == 1 and w.skin_id == "06"
