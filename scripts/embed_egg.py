"""CI only: write desktop/_egg.py from the GENESIS_HELIX_CODE secret (never committed).

Without the secret it writes nothing, so the build simply has no egg (and says so in the log).
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop.egg import scramble  # noqa: E402

code = os.environ.get("GENESIS_HELIX_CODE", "").strip()
if not code:
    print("Genesis egg: GENESIS_HELIX_CODE not set; building without the egg.")
    sys.exit(0)
if not re.fullmatch(r"GEN-[A-Z2-7]{4}-[A-Z2-7]{4}-[A-Z2-7]{4}", code):
    sys.exit("Genesis egg: GENESIS_HELIX_CODE is not in GEN-XXXX-XXXX-XXXX form")
(ROOT / "desktop" / "_egg.py").write_text(f"DATA = {list(scramble(code.encode('ascii')))}\n", encoding="ascii")
print("Genesis egg: embedded.")
