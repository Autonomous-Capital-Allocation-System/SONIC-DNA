#!/usr/bin/env python3
"""Sonic DNA lite: prove a track, stem or whole project existed at a point in time.

How it works:
  1. Every file is hashed (SHA-256) on this machine. Audio never leaves the computer.
  2. The hashes go into a small receipt file (<name>__<time>.sonicdna.json).
  3. The receipt's own SHA-256, wrapped with a random nonce, is sent to the free
     OpenTimestamps calendars, which anchor it in a Bitcoin block (usually 1-6 hours).
  4. The proof is saved next to the receipt as <receipt>.ots.

Anyone can later check the receipt with this tool, or with any standard
OpenTimestamps verifier (the .ots stamps the receipt JSON file itself).

Commands:
  stamp  PATH [--label TEXT] [--out DIR]   create a receipt + proof
  upgrade RECEIPT                          fetch the Bitcoin confirmation once ready
  verify RECEIPT [--path PATH]             check the files and the Bitcoin anchor
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from opentimestamps.calendar import CommitmentNotFoundError, RemoteCalendar
from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
from opentimestamps.core.op import OpAppend, OpSHA256
from opentimestamps.core.serialize import StreamDeserializationContext, StreamSerializationContext
from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp

VERSION = "0.1.0-beta.2"
FORMAT = "sonicdna-manifest/1"
USER_AGENT = f"sonicdna/{VERSION}"
RECEIPT_SUFFIX = ".sonicdna.json"
PROOF_SUFFIX = RECEIPT_SUFFIX + ".ots"

# Public aggregation pools (the same defaults the official `ots` client uses).
DEFAULT_CALENDARS = [
    "https://a.pool.opentimestamps.org",
    "https://b.pool.opentimestamps.org",
    "https://a.pool.eternitywall.com",
    "https://ots.btc.catallaxy.com",
]
# A proof file names the calendar to ask for its upgrade. Only contact known ones,
# so a tampered .ots cannot make this tool call an arbitrary server.
TRUSTED_CALENDAR_HOST_SUFFIXES = (
    ".calendar.opentimestamps.org",
    ".calendar.eternitywall.com",
    ".calendar.catallaxy.com",
)
# Two independent explorers to check the Bitcoin block (no local node needed).
EXPLORERS = ["https://blockstream.info/api", "https://mempool.space/api"]

SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
CHUNK = 1 << 20


# ---------------------------------------------------------------- hashing / manifest

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def _skip(p: Path) -> bool:
    return p.name in SKIP_NAMES or p.name.endswith(RECEIPT_SUFFIX) or p.name.endswith(PROOF_SUFFIX)


def scan(target: Path) -> list[dict]:
    """Hash a single file, or every file under a folder (sorted, relative POSIX paths)."""
    if target.is_file():
        return [{"path": target.name, "bytes": target.stat().st_size, "sha256": sha256_file(target)}]
    files = []
    for p in target.rglob("*"):
        if p.is_file() and not _skip(p):
            files.append({
                "path": p.relative_to(target).as_posix(),
                "bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            })
    files.sort(key=lambda f: f["path"])
    return files


def build_manifest(target: Path, label: str, files: list[dict], now: dt.datetime) -> bytes:
    manifest = {
        "format": FORMAT,
        "tool": f"sonicdna {VERSION}",
        "label": label,
        "created_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "created_utc is self-reported. The Bitcoin timestamp in the .ots proof is the real evidence.",
        "kind": "file" if target.is_file() else "folder",
        "target": target.name,
        "file_count": len(files),
        "total_bytes": sum(f["bytes"] for f in files),
        "files": files,
    }
    return (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def compare(expected: list[dict], actual: list[dict]) -> dict:
    exp = {f["path"]: f["sha256"] for f in expected}
    act = {f["path"]: f["sha256"] for f in actual}
    return {
        "matched": sorted(p for p in exp if act.get(p) == exp[p]),
        "changed": sorted(p for p in exp if p in act and act[p] != exp[p]),
        "missing": sorted(p for p in exp if p not in act),
        "added": sorted(p for p in act if p not in exp),
    }


# ---------------------------------------------------------------- OpenTimestamps

def is_trusted_calendar(uri: str) -> bool:
    u = urlparse(uri)
    return u.scheme == "https" and bool(u.hostname) and u.hostname.endswith(TRUSTED_CALENDAR_HOST_SUFFIXES)


def make_calendar(url: str):
    return RemoteCalendar(url, user_agent=USER_AGENT)


def stamp_digest(digest: bytes, calendars: list[str], timeout: int = 15) -> tuple[DetachedTimestampFile, list[str]]:
    dtf = DetachedTimestampFile(OpSHA256(), Timestamp(digest))
    tip = dtf.timestamp.ops.add(OpAppend(os.urandom(16))).ops.add(OpSHA256())
    accepted = []
    for url in calendars:
        try:
            tip.merge(make_calendar(url).submit(tip.msg, timeout=timeout))
            accepted.append(url)
        except Exception as e:  # one calendar being down is normal
            print(f"  ! calendar {url} did not answer ({e.__class__.__name__})", file=sys.stderr)
    return dtf, accepted


def save_proof(dtf: DetachedTimestampFile, path: Path) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        dtf.serialize(StreamSerializationContext(f))
    os.replace(tmp, path)


def load_proof(path: Path) -> DetachedTimestampFile:
    with open(path, "rb") as f:
        return DetachedTimestampFile.deserialize(StreamDeserializationContext(f))


def _attested_stamps(stamp: Timestamp):
    if stamp.attestations:
        yield stamp
    for sub in stamp.ops.values():
        yield from _attested_stamps(sub)


def bitcoin_attestations(stamp: Timestamp) -> list[tuple[bytes, BitcoinBlockHeaderAttestation]]:
    return [(m, a) for m, a in stamp.all_attestations() if isinstance(a, BitcoinBlockHeaderAttestation)]


def upgrade_stamp(stamp: Timestamp, timeout: int = 15) -> bool:
    """Ask the calendars for the Bitcoin part of the proof. Returns True if something new arrived."""
    before = len(bitcoin_attestations(stamp))
    for sub in list(_attested_stamps(stamp)):
        for att in list(sub.attestations):
            if not isinstance(att, PendingAttestation):
                continue
            if not is_trusted_calendar(att.uri):
                print(f"  ! skipping unknown calendar in proof: {att.uri}", file=sys.stderr)
                continue
            try:
                sub.merge(make_calendar(att.uri).get_timestamp(sub.msg, timeout=timeout))
            except CommitmentNotFoundError:
                pass  # not confirmed yet
            except Exception as e:
                print(f"  ! calendar {att.uri} did not answer ({e.__class__.__name__})", file=sys.stderr)
    return len(bitcoin_attestations(stamp)) > before


def _http_get(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode()


def check_block(height: int, msg: bytes) -> tuple[bool | None, int | None, list[str]]:
    """Compare the proof's merkle root with the real Bitcoin block, via two explorers.
    Returns (verdict, block_time, notes). verdict None = no explorer reachable."""
    want = msg[::-1].hex()  # explorers show merkle roots byte-reversed
    verdicts, times, notes = [], [], []
    for base in EXPLORERS:
        try:
            block_hash = _http_get(f"{base}/block-height/{height}").strip()
            block = json.loads(_http_get(f"{base}/block/{block_hash}"))
            ok = block["merkle_root"] == want
            verdicts.append(ok)
            times.append(int(block["timestamp"]))
            notes.append(f"{urlparse(base).hostname}: {'match' if ok else 'MISMATCH'}")
        except Exception as e:
            notes.append(f"{urlparse(base).hostname}: unreachable ({e.__class__.__name__})")
    if not verdicts:
        return None, None, notes
    return all(verdicts), min(times), notes


# ---------------------------------------------------------------- engine API (used by the CLI and the desktop app)

class StampError(Exception):
    """A stamp could not be made; the message is safe to show to a user."""


@dataclass
class StampResult:
    receipt: Path
    proof: Path
    label: str
    target: Path
    file_count: int
    total_bytes: int
    accepted: list[str]
    created_utc: str


@dataclass
class CheckResult:
    receipt: Path
    label: str = ""
    target: str = ""
    status: str = "pending"  # confirmed | pending | unreachable | changed | tampered | bad_block
    proof_matches: bool = True
    files_found: bool = False
    diff: dict | None = None
    upgraded_now: bool = False
    block_height: int | None = None
    block_time: int | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def block_time_text(self) -> str:
        if self.block_time is None:
            return ""
        return dt.datetime.fromtimestamp(self.block_time, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def receipt_paths(receipt: Path) -> tuple[Path, Path]:
    receipt = Path(receipt)
    if receipt.name.endswith(PROOF_SUFFIX):
        receipt = receipt.with_name(receipt.name[: -len(".ots")])
    return receipt, receipt.with_name(receipt.name + ".ots")


def stamp_path(target: Path, label: str = "", out_dir: Path | None = None,
               calendars: list[str] | None = None, progress=lambda msg: None) -> StampResult:
    target = Path(target).resolve()
    if not target.exists():
        raise StampError(f"Not found: {target}")
    now = dt.datetime.now(dt.timezone.utc)
    progress(f"Hashing {target.name} ...")
    files = scan(target)
    if not files:
        raise StampError("Nothing to stamp: the folder has no files.")
    manifest = build_manifest(target, label, files, now)
    out_dir = Path(out_dir).resolve() if out_dir else target.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", target.stem if target.is_file() else target.name).strip("_") or "item"
    receipt = out_dir / f"{safe}__{now.strftime('%Y%m%d-%H%M%S')}{RECEIPT_SUFFIX}"
    proof = receipt.with_name(receipt.name + ".ots")
    calendars = list(calendars or DEFAULT_CALENDARS)
    progress(f"Sending a 32-byte fingerprint to {len(calendars)} timestamp calendars (no audio is uploaded) ...")
    dtf, accepted = stamp_digest(hashlib.sha256(manifest).digest(), calendars)
    if not accepted:
        raise StampError("No timestamp calendar answered. Check the internet connection and try again.")
    receipt.write_bytes(manifest)
    save_proof(dtf, proof)
    return StampResult(receipt, proof, label, target, len(files), sum(f["bytes"] for f in files),
                       accepted, now.strftime("%Y-%m-%dT%H:%M:%SZ"))


def upgrade_receipt(receipt: Path) -> bool | None:
    """True = confirmation fetched now, False = not yet, None = already confirmed."""
    _, proof = receipt_paths(receipt)
    dtf = load_proof(proof)
    if bitcoin_attestations(dtf.timestamp):
        return None
    if upgrade_stamp(dtf.timestamp):
        save_proof(dtf, proof)
        return True
    return False


def check_receipt(receipt: Path, path: Path | None = None, upgrade: bool = True) -> CheckResult:
    receipt, proof = receipt_paths(receipt)
    for p in (receipt, proof):
        if not p.exists():
            raise StampError(f"Not found: {p}")
    data = receipt.read_bytes()
    dtf = load_proof(proof)
    manifest = json.loads(data)
    res = CheckResult(receipt=receipt, label=manifest.get("label", ""), target=manifest.get("target", ""))

    if not isinstance(dtf.file_hash_op, OpSHA256) or dtf.file_digest != hashlib.sha256(data).digest():
        res.proof_matches, res.status = False, "tampered"
        return res

    target = Path(path).resolve() if path else receipt.parent / manifest["target"]
    if target.exists():
        res.files_found = True
        res.diff = compare(manifest["files"], scan(target))

    if upgrade and not bitcoin_attestations(dtf.timestamp) and upgrade_stamp(dtf.timestamp):
        save_proof(dtf, proof)
        res.upgraded_now = True

    btc = bitcoin_attestations(dtf.timestamp)
    anchor = "pending"
    if btc:
        anchor = "unreachable"
        res.block_height = min(a.height for _, a in btc)
        for msg, att in sorted(btc, key=lambda x: x[1].height):
            verdict, when, notes = check_block(att.height, msg)
            if verdict is False:
                anchor, res.block_height, res.notes = "bad_block", att.height, notes
                break
            if verdict is True and anchor != "confirmed":
                anchor, res.block_height, res.block_time, res.notes = "confirmed", att.height, when, notes
    changed = bool(res.diff and (res.diff["changed"] or res.diff["missing"]))
    res.status = "bad_block" if anchor == "bad_block" else "changed" if changed else anchor
    return res


def describe_check(res: CheckResult) -> list[str]:
    """Plain-language lines for a check result (shared by the CLI and the app)."""
    lines = [f"Receipt: {res.receipt.name}  ({res.label or 'no label'})"]
    if not res.proof_matches:
        lines.append("  [FAIL] The proof does not match this receipt. The receipt was edited or the files were mixed up.")
        return lines
    lines.append("  [ok]   Proof matches the receipt.")
    if res.diff is None:
        lines.append("  [info] Files not found next to the receipt; checked the receipt only. Point at them with --path.")
    else:
        d = res.diff
        if d["changed"] or d["missing"]:
            lines.append(f"  [DIFF] {len(d['matched'])} file(s) match, {len(d['changed'])} changed, {len(d['missing'])} missing.")
            lines += [f"           changed: {p}" for p in d["changed"][:20]]
            lines += [f"           missing: {p}" for p in d["missing"][:20]]
        else:
            lines.append(f"  [ok]   All {len(d['matched'])} file(s) match the receipt exactly.")
        if d["added"]:
            lines.append(f"  [info] {len(d['added'])} newer file(s) not in this receipt (fine; stamp again to include them).")
    if res.upgraded_now:
        lines.append("  [info] Bitcoin confirmation just arrived; proof updated.")
    if res.status == "bad_block":
        lines.append(f"  [FAIL] Block {res.block_height} does not match the proof ({'; '.join(res.notes)}).")
    elif res.block_time is not None:
        lines.append(f"  [ok]   Anchored in Bitcoin block {res.block_height}, mined {res.block_time_text} ({'; '.join(res.notes)}).")
        lines.append("")
        lines.append(f"Proven: these exact files existed no later than {res.block_time_text}.")
    elif res.block_height is not None:
        lines.append(f"  [info] Proof points at Bitcoin block {res.block_height}, but no explorer was reachable to check it.")
    else:
        lines.append("  [wait] Not in a Bitcoin block yet (normal for the first few hours). Run verify or upgrade later.")
    return lines


# ---------------------------------------------------------------- commands

def cmd_stamp(args) -> int:
    try:
        r = stamp_path(Path(args.path), args.label or "", Path(args.out) if args.out else None,
                       args.calendar, progress=print)
    except StampError as e:
        print(str(e), file=sys.stderr)
        return 1 if "calendar" in str(e) else 2
    print(f"\nStamped {r.file_count} file(s), {r.total_bytes:,} bytes.")
    print(f"  Receipt: {r.receipt}")
    print(f"  Proof:   {r.proof}")
    print(f"  Accepted by {len(r.accepted)} calendar(s).")
    print("\nThe Bitcoin confirmation usually lands within 1-6 hours. Then run:")
    print(f'  sonicdna upgrade "{r.receipt}"')
    print("Keep the receipt and the .ots proof together. Together they are your evidence.")
    return 0


def cmd_upgrade(args) -> int:
    receipt, proof = receipt_paths(Path(args.receipt).resolve())
    if not proof.exists():
        print(f"Proof not found: {proof}", file=sys.stderr)
        return 2
    got = upgrade_receipt(receipt)
    if got is None:
        print("Already confirmed in Bitcoin. Nothing to do.")
    elif got:
        print("Bitcoin confirmation received and saved. Run `sonicdna verify` to check it.")
    else:
        print("Not confirmed yet. Try again later (usually 1-6 hours after stamping).")
    return 0


def cmd_verify(args) -> int:
    try:
        res = check_receipt(Path(args.receipt).resolve(), Path(args.path) if args.path else None)
    except StampError as e:
        print(str(e), file=sys.stderr)
        return 2
    print("\n".join(describe_check(res)))
    return 1 if res.status in ("tampered", "bad_block", "changed") else 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="sonicdna", description="Sonic DNA lite: Bitcoin-timestamped proof that your music existed.")
    ap.add_argument("--version", action="version", version=f"sonicdna {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stamp", help="create a receipt + proof for a file or folder")
    s.add_argument("path")
    s.add_argument("--label", help='e.g. "Midnight Drive - mixdown v3"')
    s.add_argument("--out", help="folder for the receipt (default: next to the file/folder)")
    s.add_argument("--calendar", action="append", help=argparse.SUPPRESS)
    s.set_defaults(func=cmd_stamp)
    u = sub.add_parser("upgrade", help="fetch the Bitcoin confirmation for a receipt")
    u.add_argument("receipt")
    u.set_defaults(func=cmd_upgrade)
    v = sub.add_parser("verify", help="check a receipt against the files and Bitcoin")
    v.add_argument("receipt")
    v.add_argument("--path", help="where the stamped file/folder is now, if it moved")
    v.set_defaults(func=cmd_verify)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "calendar", None) is None and args.cmd == "stamp":
        args.calendar = list(DEFAULT_CALENDARS)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
