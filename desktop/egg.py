"""Hidden ACAS Genesis artifact ("The Helix").

The code is NOT in this repo (the repo goes public during CI builds). CI writes it into
``desktop/_egg.py`` from the GENESIS_HELIX_CODE secret, lightly scrambled so it is not a plain
string in the binary. Dev builds have no ``_egg.py`` and simply have no egg.
"""
from __future__ import annotations

import time

CLAIM_URL = "https://genesis.acasintelligence.com"
CLICKS_NEEDED = 7
WINDOW_SECONDS = 3.0
_KEY = b"sonic-dna:the-strand-remembers"


def scramble(data: bytes) -> bytes:
    """XOR with a fixed key; applying it twice gives the input back."""
    return bytes(b ^ _KEY[i % len(_KEY)] for i, b in enumerate(data))


def code() -> str | None:
    try:
        from desktop import _egg  # generated at build time; absent in dev checkouts
    except ImportError:
        return None
    return scramble(bytes(_egg.DATA)).decode("ascii")


class ClickCounter:
    """True once CLICKS_NEEDED clicks land within WINDOW_SECONDS."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.times: list[float] = []

    def click(self) -> bool:
        now = self.clock()
        self.times = [t for t in self.times if now - t <= WINDOW_SECONDS] + [now]
        if len(self.times) >= CLICKS_NEEDED:
            self.times = []
            return True
        return False
