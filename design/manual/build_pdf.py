"""Build docs/manual/SonicDNA-<version>-User-Guide.pdf from design/manual/manual.html.

    python design/manual/build_pdf.py            # PDF
    python design/manual/build_pdf.py --pages    # PDF + one PNG per page (needs pypdfium2) for checking

Uses headless Microsoft Edge with its own throwaway profile, and waits for that one process
tree to exit (it is killed by PID on timeout), so no stray browser processes are left behind.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HTML = ROOT / "design" / "manual" / "manual.html"
EDGE = Path(r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")


def version() -> str:
    m = re.search(r'^VERSION = "([^"]+)"', (ROOT / "sonicdna.py").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "dev"


def build(out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(r"E:/build/sonicdna-manual") if Path("E:/").exists() else Path(tempfile.gettempdir())
    work.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix="edge-profile-", dir=work))
    cmd = [str(EDGE), "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
           f"--user-data-dir={profile}", "--no-pdf-header-footer", "--virtual-time-budget=4000",
           f"--print-to-pdf={out}", HTML.as_uri()]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        proc.wait(timeout=120)
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    # msedge.exe hands the job to a child process and returns early: wait until the processes
    # using OUR profile are gone (killed by PID on timeout), then for the file to be complete.
    import time
    deadline = time.time() + 120
    while time.time() < deadline and _edge_pids(profile):
        time.sleep(1)
    for pid in _edge_pids(profile):
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    if not out.exists() or out.stat().st_size < 10_000:
        raise SystemExit(f"PDF was not written: {out}")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")


def _edge_pids(profile: Path) -> list[int]:
    """PIDs of msedge.exe processes started with this build's own --user-data-dir."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
          f"Where-Object {{ $_.CommandLine -like '*{profile.name}*' }} | ForEach-Object {{ $_.ProcessId }}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    return [int(x) for x in r.stdout.split() if x.isdigit()]


def pages(pdf: Path, out_dir: Path) -> None:
    import pypdfium2 as pdfium

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf))
    for i in range(len(doc)):
        doc[i].render(scale=1.4).to_pil().save(out_dir / f"page-{i + 1:02d}.png")
    print(f"{len(doc)} pages -> {out_dir}")


if __name__ == "__main__":
    pdf = ROOT / "docs" / "manual" / f"SonicDNA-{version()}-User-Guide.pdf"
    build(pdf)
    if "--pages" in sys.argv:
        pages(pdf, Path(r"E:/build/sonicdna-manual/pages"))
