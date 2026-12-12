"""The plugin's C++ stamper must produce receipts the Python engine and the desktop app accept unchanged.

- The C++ unit-test vectors (plugin/tests/vectors/ots_vectors.json) must be exactly what this Python
  engine produces today (always runs).
- A WAV stamped by the C++ stamper (`sonicdna_stamp`, built from plugin/) verifies with the engine and
  imports into the desktop app. Skipped when the binary is not built (point SONICDNA_PLUGIN_CLI at it,
  or build it under E:\\build\\sonicdna-plugin or plugin/build).
- The same against the live OpenTimestamps calendars: only with SONICDNA_LIVE=1 (network).
"""
import hashlib
import json
import math
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "plugin" / "tests"))

import make_vectors  # noqa: E402
import sonicdna  # noqa: E402
from desktop.store import Store  # noqa: E402
from test_sonicdna import FakeCalendar  # noqa: E402


def _cli() -> Path | None:
    exe = "sonicdna_stamp.exe" if sys.platform == "win32" else "sonicdna_stamp"
    candidates = [os.environ.get("SONICDNA_PLUGIN_CLI", "")]
    for base in (Path("E:/build/sonicdna-plugin"), ROOT / "plugin" / "build", ROOT / "build" / "plugin"):
        candidates += [base / "sonicdna_stamp_artefacts" / cfg / exe for cfg in ("Release", "Debug", "")]
    return next((Path(c) for c in candidates if c and Path(c).is_file()), None)


def _float_wav(path: Path, rate: int = 48000, channels: int = 2, seconds: float = 0.5) -> None:
    """A 32-bit float WAV, like the plugin records."""
    frames = int(rate * seconds)
    data = b"".join(struct.pack("<f", math.sin(2 * math.pi * 440 * i / rate) * (0.5 if c else 0.25))
                    for i in range(frames) for c in range(channels))
    fmt = struct.pack("<HHIIHH", 3, channels, rate, rate * channels * 4, channels * 4, 32)
    path.write_bytes(b"RIFF" + struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(data)) + b"WAVE"
                     + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data)


def _stamp_with_cli(cli: Path, wav: Path, label: str, fake: bool) -> Path:
    args = [str(cli), str(wav), "--label", label] + (["--fake-calendar"] if fake else [])
    p = subprocess.run(args, capture_output=True, timeout=180)
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")
    return Path(p.stdout.decode("utf-8").strip())


def _assert_engine_accepts(receipt: Path, wav: Path, label: str) -> sonicdna.CheckResult:
    raw = receipt.read_bytes()
    manifest = json.loads(raw)
    assert manifest["format"] == sonicdna.FORMAT and manifest["kind"] == "file"
    assert manifest["target"] == wav.name and manifest["label"] == label
    assert manifest["files"] == [{"path": wav.name, "bytes": wav.stat().st_size,
                                  "sha256": hashlib.sha256(wav.read_bytes()).hexdigest()}]
    assert manifest["tool"] == f"sonicdna plugin {sonicdna.VERSION}"
    # Byte-identical to the engine's own receipt for the same file, label and time (only "tool" differs).
    created = sonicdna.dt.datetime.strptime(manifest["created_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=sonicdna.dt.timezone.utc)
    ours = sonicdna.build_manifest(wav, label, sonicdna.scan(wav), created)
    assert raw == ours.replace(f'"tool": "sonicdna {sonicdna.VERSION}"'.encode(),
                               f'"tool": "sonicdna plugin {sonicdna.VERSION}"'.encode())
    # The receipt name follows the engine's rule.
    stamp = manifest["created_utc"].replace("-", "").replace(":", "").replace("T", "-").rstrip("Z")
    assert receipt.name == f"{sonicdna.re.sub(r'[^A-Za-z0-9._-]+', '_', wav.stem).strip('_')}__{stamp}.sonicdna.json"
    # The proof is canonical: python-opentimestamps re-serializes it to the same bytes.
    proof = receipt.with_name(receipt.name + ".ots")
    tmp = proof.with_name("roundtrip.ots")
    sonicdna.save_proof(sonicdna.load_proof(proof), tmp)
    assert tmp.read_bytes() == proof.read_bytes()
    tmp.unlink()
    return sonicdna.check_receipt(receipt)


def test_cpp_vectors_are_what_the_python_engine_produces():
    committed = (ROOT / "plugin" / "tests" / "vectors" / "ots_vectors.json").read_text(encoding="utf-8")
    assert committed == make_vectors.render(make_vectors.generate()), \
        "run: python plugin/tests/make_vectors.py (then rebuild + rerun the C++ tests)"


def test_plugin_stamp_verifies_with_engine_and_imports_into_app(tmp_path, monkeypatch):
    cli = _cli()
    if cli is None:
        if os.environ.get("SONICDNA_REQUIRE_PLUGIN_CLI") == "1":  # CI plugin jobs: never skip silently
            pytest.fail("sonicdna_stamp not found; set SONICDNA_PLUGIN_CLI")
        pytest.skip("sonicdna_stamp not built (cmake -S plugin -B <dir>; set SONICDNA_PLUGIN_CLI)")
    FakeCalendar.submitted = []
    monkeypatch.setattr(sonicdna, "make_calendar", lambda url: FakeCalendar(url))
    wav = tmp_path / "Midnight Café - master v2-20261211-101500.wav"
    _float_wav(wav)
    label = 'Midnight "Café" master'
    receipt = _stamp_with_cli(cli, wav, label, fake=True)
    res = _assert_engine_accepts(receipt, wav, label)
    assert res.proof_matches and res.status == "pending"
    assert res.diff == {"matched": [wav.name], "changed": [], "missing": [], "added": []}
    assert sonicdna.main(["verify", str(receipt)]) == 0
    # The desktop app's history accepts it unchanged.
    store = Store(tmp_path / "data" / "history.json")
    entry = store.import_receipt(receipt)
    assert entry["item"] == wav.name and entry["label"] == label and entry["files"] == 1
    # Editing the bounce afterwards is detected.
    wav.write_bytes(wav.read_bytes() + b"\x00")
    assert sonicdna.check_receipt(receipt).status == "changed"


@pytest.mark.skipif(os.environ.get("SONICDNA_LIVE") != "1", reason="network test: set SONICDNA_LIVE=1")
def test_plugin_stamp_against_live_calendars(tmp_path):
    cli = _cli()
    if cli is None:
        pytest.skip("sonicdna_stamp not built")
    wav = tmp_path / "live-check.wav"
    _float_wav(wav, seconds=0.1)
    receipt = _stamp_with_cli(cli, wav, "live compat check", fake=False)
    res = _assert_engine_accepts(receipt, wav, "live compat check")
    assert res.proof_matches and res.status in ("pending", "confirmed")
    assert res.diff["matched"] == [wav.name]
    proof = sonicdna.load_proof(receipt.with_name(receipt.name + ".ots"))
    pending = [a.uri for _, a in proof.timestamp.all_attestations() if isinstance(a, sonicdna.PendingAttestation)]
    assert pending and all(sonicdna.is_trusted_calendar(u) for u in pending)
