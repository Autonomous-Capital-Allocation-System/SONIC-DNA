import hashlib
import json
import sys
from pathlib import Path

import pytest
from opentimestamps.calendar import CommitmentNotFoundError
from opentimestamps.core.notary import PendingAttestation
from opentimestamps.core.timestamp import Timestamp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sonicdna  # noqa: E402


class FakeCalendar:
    """Stands in for a real OpenTimestamps calendar: no network in tests."""
    submitted = []

    def __init__(self, url, user_agent=None):
        self.url = url

    def submit(self, digest, timeout=None):
        FakeCalendar.submitted.append(digest)
        t = Timestamp(digest)
        t.attestations.add(PendingAttestation("https://alice.btc.calendar.opentimestamps.org"))
        return t

    def get_timestamp(self, commitment, timeout=None):
        raise CommitmentNotFoundError("not yet")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    FakeCalendar.submitted = []
    monkeypatch.setattr(sonicdna, "make_calendar", lambda url: FakeCalendar(url))


@pytest.fixture
def project(tmp_path):
    p = tmp_path / "My Song"
    (p / "stems").mkdir(parents=True)
    (p / "stems" / "kick.wav").write_bytes(b"RIFF kick")
    (p / "stems" / "vox.wav").write_bytes(b"RIFF vox")
    (p / "song.als").write_bytes(b"ableton project")
    (p / "Thumbs.db").write_bytes(b"junk")
    return p


def _receipt(folder: Path) -> Path:
    return next(folder.glob("*" + sonicdna.RECEIPT_SUFFIX))


def test_scan_hashes_sorted_and_skips_junk(project):
    files = sonicdna.scan(project)
    assert [f["path"] for f in files] == ["song.als", "stems/kick.wav", "stems/vox.wav"]
    assert files[1]["sha256"] == hashlib.sha256(b"RIFF kick").hexdigest()


def test_compare_reports_changes():
    exp = [{"path": "a", "sha256": "1"}, {"path": "b", "sha256": "2"}, {"path": "c", "sha256": "3"}]
    act = [{"path": "a", "sha256": "1"}, {"path": "b", "sha256": "X"}, {"path": "d", "sha256": "4"}]
    d = sonicdna.compare(exp, act)
    assert d == {"matched": ["a"], "changed": ["b"], "missing": ["c"], "added": ["d"]}


def test_stamp_writes_receipt_and_matching_proof(project, tmp_path):
    out = tmp_path / "receipts"
    assert sonicdna.main(["stamp", str(project), "--label", "mix v1", "--out", str(out)]) == 0
    receipt = _receipt(out)
    manifest = json.loads(receipt.read_bytes())
    assert manifest["label"] == "mix v1" and manifest["file_count"] == 3
    dtf = sonicdna.load_proof(receipt.with_name(receipt.name + ".ots"))
    assert dtf.file_digest == hashlib.sha256(receipt.read_bytes()).digest()
    # Only a nonce-wrapped hash went out, never the raw receipt digest or any file content.
    assert len(FakeCalendar.submitted) == len(sonicdna.DEFAULT_CALENDARS)
    assert all(len(d) == 32 and d != dtf.file_digest for d in FakeCalendar.submitted)


def test_receipts_are_not_hashed_into_the_next_stamp(project):
    assert sonicdna.main(["stamp", str(project / "stems" / "kick.wav"), "--out", str(project)]) == 0
    assert [f["path"] for f in sonicdna.scan(project)] == ["song.als", "stems/kick.wav", "stems/vox.wav"]


def test_verify_pending_is_ok_then_detects_edit(project, tmp_path, capsys):
    out = tmp_path / "r"
    sonicdna.main(["stamp", str(project), "--out", str(out)])
    receipt = _receipt(out)
    assert sonicdna.main(["verify", str(receipt), "--path", str(project)]) == 0
    assert "Not in a Bitcoin block yet" in capsys.readouterr().out
    (project / "stems" / "vox.wav").write_bytes(b"RIFF vox EDITED")
    assert sonicdna.main(["verify", str(receipt), "--path", str(project)]) == 1
    assert "changed: stems/vox.wav" in capsys.readouterr().out


def test_tampered_receipt_fails(project, tmp_path, capsys):
    out = tmp_path / "r"
    sonicdna.main(["stamp", str(project), "--out", str(out)])
    receipt = _receipt(out)
    receipt.write_bytes(receipt.read_bytes().replace(b'"label": ""', b'"label": "forged"'))
    assert sonicdna.main(["verify", str(receipt)]) == 1
    assert "does not match this receipt" in capsys.readouterr().out


def test_only_known_calendars_are_contacted():
    assert sonicdna.is_trusted_calendar("https://alice.btc.calendar.opentimestamps.org")
    assert sonicdna.is_trusted_calendar("https://finney.calendar.eternitywall.com")
    assert not sonicdna.is_trusted_calendar("http://alice.btc.calendar.opentimestamps.org")
    assert not sonicdna.is_trusted_calendar("https://evil.example.com")
    assert not sonicdna.is_trusted_calendar("https://calendar.opentimestamps.org.evil.com")
