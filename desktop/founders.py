"""ACAS Founders badge: load a .acasperk file, verify it offline, show "FOUNDER #0001".

The pass is an Ed25519-signed token from ACAS Genesis (same wire format as ACAS licenses, different
key). Only the public key is here. Nothing is sent anywhere: the check is fully offline.
"""
from __future__ import annotations

import base64
import json
import shutil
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


def load_saved(data_dir: Path, public_hex: str | None = None) -> int | None:
    f = data_dir / PASS_FILE
    try:
        return founder_number(f.read_text(encoding="utf-8"), public_hex) if f.exists() else None
    except OSError:
        return None


def install(src: Path, data_dir: Path, public_hex: str | None = None) -> int | None:
    """Verify ``src`` and keep a copy in the app data folder. Returns the number, or None if invalid."""
    try:
        number = founder_number(src.read_text(encoding="utf-8", errors="replace"), public_hex)
    except OSError:
        return None
    if number is None:
        return None
    data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, data_dir / PASS_FILE)
    return number


def badge_text(number: int) -> str:
    return f"FOUNDER #{number:04d}"
