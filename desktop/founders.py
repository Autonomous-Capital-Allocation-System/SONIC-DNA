"""ACAS Founders badge: load a .acasperk file, verify it offline, show "FOUNDER #0001".

The pass is an Ed25519-signed token from ACAS Genesis (same wire format as ACAS licenses, different
key). Only the public key is here. Nothing is sent anywhere: the check is fully offline.

One pass serves every ACAS product: it lives in the shared folder
``<user app data>/ACAS Tools/Founders/founders.acasperk`` (Windows ``%APPDATA%/ACAS Tools/Founders``,
Mac ``~/Library/Application Support/ACAS Tools/Founders``). Older Sonic DNA builds kept it in the
app's own data folder; such a pass is copied to the shared folder the first time it is found.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

GENESIS_PUBLIC_KEY_HEX = "d8be2903dc9236d34144b1cbce5486bc446349c85214183a3422b23b565cdfdb"
LOUNGE_URL = "https://genesis.acasintelligence.com/founders"
PASS_FILE = "founders.acasperk"


def _b64url(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def verify_token(token: str, public_hex: str | None = None) -> dict | None:
    try:
        p, s = token.strip().split(".")
        body = _b64url(p)
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex or GENESIS_PUBLIC_KEY_HEX)).verify(_b64url(s), body)
        payload = json.loads(body)
        return payload if payload.get("v") == 1 else None
    except Exception:
        return None


def founder_number(text: str, public_hex: str | None = None) -> int | None:
    """The Founders number in a pass file's text, or None if it holds no valid Founders pass."""
    for line in text.split()[:10]:
        payload = verify_token(line, public_hex)
        if payload and payload.get("p") == "FOUNDERS" and isinstance(payload.get("n"), int):
            return payload["n"]
    return None


def shared_dir() -> Path:
    """The Founders folder every ACAS product reads (override: ACAS_FOUNDERS_DIR, used by tests/QA)."""
    override = os.environ.get("ACAS_FOUNDERS_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "ACAS Tools" / "Founders"


def _read_number(f: Path, public_hex: str | None) -> int | None:
    try:
        return founder_number(f.read_text(encoding="utf-8", errors="replace"), public_hex) if f.is_file() else None
    except OSError:
        return None


def load_saved(data_dir: Path | None = None, public_hex: str | None = None, shared: Path | None = None) -> int | None:
    """The saved Founders number: the shared ACAS pass first, then this app's legacy copy (migrated)."""
    shared_file = (shared or shared_dir()) / PASS_FILE
    number = _read_number(shared_file, public_hex)
    if number is not None or data_dir is None:
        return number
    legacy = data_dir / PASS_FILE
    number = _read_number(legacy, public_hex)
    if number is not None and not shared_file.exists():
        try:  # migrate: copy to the shared folder; the old copy stays as a fallback
            shared_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(legacy, shared_file)
        except OSError:
            pass
    return number


def install(src: Path, public_hex: str | None = None, shared: Path | None = None) -> int | None:
    """Verify ``src`` and keep a copy in the shared ACAS Founders folder. Returns the number, or None if invalid."""
    number = _read_number(Path(src), public_hex)
    if number is None:
        return None
    dest = (shared or shared_dir()) / PASS_FILE
    dest.parent.mkdir(parents=True, exist_ok=True)
    if Path(src).resolve() != dest.resolve():
        tmp = dest.with_name(dest.name + ".tmp")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
    return number


def badge_text(number: int) -> str:
    return f"FOUNDER #{number:04d}"
