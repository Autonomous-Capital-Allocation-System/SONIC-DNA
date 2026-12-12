"""Test vectors for the C++ plugin, produced by the Python engine (the reference implementation).

    .venv\\Scripts\\python plugin\\tests\\make_vectors.py          # rewrite plugin/tests/vectors/ots_vectors.json
    tests/test_plugin_compat.py checks the committed file is still what the engine produces.

Every value goes through the real engine code paths: sonicdna.stamp_digest (with the nonce and
calendar answers fixed), sonicdna.build_manifest and the engine's receipt-name rule. Strings are
stored as hex of their UTF-8 bytes so the C++ side compares raw bytes.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import sonicdna  # noqa: E402
from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation  # noqa: E402
from opentimestamps.core.op import OpAppend, OpPrepend, OpSHA256  # noqa: E402
from opentimestamps.core.serialize import BytesDeserializationContext, BytesSerializationContext  # noqa: E402
from opentimestamps.core.timestamp import Timestamp  # noqa: E402

OUT = Path(__file__).resolve().parent / "vectors" / "ots_vectors.json"
DEMO_PROOF = ROOT / "demo" / "Demo_Song__20261210-054231.sonicdna.json.ots"


def hx(b: bytes) -> str:
    return b.hex()


def ser(stamp: Timestamp) -> bytes:
    ctx = BytesSerializationContext()
    stamp.serialize(ctx)
    return ctx.getbytes()


# ---- calendar answers, built as functions of the tip message (what a calendar receives)

def ans_fake(tip):  # == tests/test_sonicdna.py FakeCalendar
    t = Timestamp(tip)
    t.attestations.add(PendingAttestation("https://alice.btc.calendar.opentimestamps.org"))
    return t


def ans_alice(tip):
    t = Timestamp(tip)
    t.ops.add(OpAppend(bytes(range(32)))).ops.add(OpSHA256()).attestations.add(
        PendingAttestation("https://alice.btc.calendar.opentimestamps.org"))
    return t


def ans_bob(tip):
    t = Timestamp(tip)
    s = t.ops.add(OpPrepend(b"\x5f\x00\xaa")).ops.add(OpSHA256())
    s.ops.add(OpAppend(b"\xfe" * 17)).ops.add(OpSHA256()).attestations.add(
        PendingAttestation("https://bob.btc.calendar.opentimestamps.org"))
    return t


def ans_finney(tip):  # same first op as alice: must merge into her branch
    t = Timestamp(tip)
    t.ops.add(OpAppend(bytes(range(32)))).ops.add(OpSHA256()).attestations.add(
        PendingAttestation("https://finney.calendar.eternitywall.com"))
    return t


def ans_catallaxy(tip):  # attestation at the tip, plus a Bitcoin-confirmed branch
    t = Timestamp(tip)
    t.attestations.add(PendingAttestation("https://ots.btc.catallaxy.com"))
    s = t.ops.add(OpPrepend(b"\x01")).ops.add(OpSHA256())
    s.attestations.add(BitcoinBlockHeaderAttestation(979517))
    s.attestations.add(BitcoinBlockHeaderAttestation(5))
    s.attestations.add(PendingAttestation("https://a.calendar.catallaxy.com"))
    s.ops.add(OpAppend(b"\x00")).attestations.add(BitcoinBlockHeaderAttestation(300))
    return t


def ans_down(tip):
    raise OSError("calendar down")


SCENARIOS = {
    "fake_x4": [ans_fake] * 4,
    "mixed_merge": [ans_alice, ans_bob, ans_finney, ans_catallaxy],
    "one_down": [ans_down, ans_bob, ans_down, ans_fake],
}


def stamp_vector(name: str, digest: bytes, nonce: bytes, answers) -> dict:
    responses: list[str | None] = []

    class Cal:
        def __init__(self, fn):
            self.fn = fn

        def submit(self, tip, timeout=None):
            stamp = self.fn(tip)  # raises for a calendar that is down
            raw = ser(stamp)
            responses.append(hx(raw))
            # Exactly what RemoteCalendar does with the HTTP body.
            return Timestamp.deserialize(BytesDeserializationContext(raw), tip)

    calendars = [f"cal{i}" for i in range(len(answers))]
    by_url = dict(zip(calendars, answers))
    orig_cal, orig_urandom = sonicdna.make_calendar, sonicdna.os.urandom
    sonicdna.make_calendar = lambda url: Cal(by_url[url])
    sonicdna.os.urandom = lambda n: nonce
    real_stderr, sys.stderr = sys.stderr, io.StringIO()
    try:
        dtf, accepted = sonicdna.stamp_digest(digest, calendars)
    finally:
        sonicdna.make_calendar, sonicdna.os.urandom, sys.stderr = orig_cal, orig_urandom, real_stderr
    # failed calendars produce no response: record them as null in call order
    out_responses = []
    it = iter(responses)
    for url in calendars:
        out_responses.append(next(it) if url in accepted else None)
    buf = io.BytesIO()
    from opentimestamps.core.serialize import StreamSerializationContext
    dtf.serialize(StreamSerializationContext(buf))
    return {"name": name, "digest": hx(digest), "nonce": hx(nonce), "responses": out_responses,
            "accepted": len(accepted), "ots": hx(buf.getvalue())}


MANIFEST_CASES = [
    # (file name, bytes, label, created_utc)
    ("Midnight Drive-20261211-101500.wav", b"RIFF....WAVEfmt fake audio", "", "2026-12-11T10:15:00Z"),
    ("Café – mix 'v3' [final].wav", b"\x00" * 1000, "Midnight Drive - master v2", "2026-01-02T03:04:05Z"),
    ("a_ b..c.wav", b"x", 'He said "hi"\n\tback\\slash \x01\x1f\x7f ü 🎵 /', "1999-12-31T23:59:59Z"),
    (".hidden", b"", "label\r\nwith\bcontrol\fchars", "2030-06-30T12:00:00Z"),
]
TOOL = f"sonicdna {sonicdna.VERSION}"


def manifest_vectors(tmp: Path) -> list[dict]:
    out = []
    for name, content, label, created in MANIFEST_CASES:
        f = tmp / name
        f.write_bytes(content)
        files = sonicdna.scan(f)
        now = dt.datetime.strptime(created, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        manifest = sonicdna.build_manifest(f, label, files, now)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", f.stem).strip("_") or "item"  # == stamp_path
        out.append({
            "name_hex": hx(name.encode()), "size": len(content), "sha256": files[0]["sha256"],
            "label_hex": hx(label.encode()), "created_utc": created, "tool": TOOL,
            "stem_hex": hx(f.stem.encode()), "safe_stem_hex": hx(safe.encode()),
            "json_hex": hx(manifest), "receipt_sha256": hashlib.sha256(manifest).hexdigest(),
        })
    return out


def generate() -> dict:
    vectors = {"generated_by": f"sonicdna {sonicdna.VERSION} (plugin/tests/make_vectors.py)", "stamps": []}
    for i, (name, answers) in enumerate(SCENARIOS.items()):
        digest = hashlib.sha256(f"receipt {name}".encode()).digest()
        nonce = bytes((7 * i + j) & 0xFF for j in range(16))
        vectors["stamps"].append(stamp_vector(name, digest, nonce, answers))
    vectors["roundtrip"] = [s["ots"] for s in vectors["stamps"]]
    if DEMO_PROOF.exists():  # a real, Bitcoin-confirmed proof
        vectors["roundtrip"].append(hx(DEMO_PROOF.read_bytes()))
    with tempfile.TemporaryDirectory() as tmp:
        vectors["manifests"] = manifest_vectors(Path(tmp))
    vectors["sha256"] = [
        {"hex": "", "sha256": hashlib.sha256(b"").hexdigest()},
        {"hex": hx(b"abc"), "sha256": hashlib.sha256(b"abc").hexdigest()},
        {"hex": hx(bytes(range(256)) * 5), "sha256": hashlib.sha256(bytes(range(256)) * 5).hexdigest()},
    ]
    return vectors


def render(vectors: dict) -> str:
    return json.dumps(vectors, indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(generate()), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
