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
