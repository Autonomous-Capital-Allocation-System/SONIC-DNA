"""Compile Sonic DNA with Nuitka for a release (called by build_windows.bat / build_mac.sh in CI).

Same recipe as SURFACE: our own code (sonicdna, sonicdna_app, desktop) ships as compiled native
code without docstrings. Output:

* Windows: ``dist/SonicDNA/`` (standalone folder with ``SonicDNA.exe``, no console) for Inno Setup
* macOS:   ``dist/SonicDNA.app`` for the .pkg step

Usage: python scripts/nuitka_build.py [--version X] [--output-dir DIR] [--dist-dir DIR] [--jobs N]
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NAME = "SonicDNA"          # file / bundle name (no space: keeps every shell step simple)
DISPLAY = "Sonic DNA"      # what users see
BUNDLE_ID = "com.acastools.sonicdna"
# Tied to the pinned PySide6 in requirements-build.txt (its binding libraries need macOS 15).
MACOS_MIN_VERSION = "15.0"
ASSETS = ("SonicDNA_logo.png", "SonicDNA.ico", "SonicDNA.icns")
NOFOLLOW = ("tests", "scripts", "pytest", "_pytest", "PyInstaller", "nuitka", "setuptools", "pip", "PIL",
            "numpy", "pandas", "matplotlib", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
            "PySide6.QtQml", "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtMultimedia")


def app_version() -> str:
    text = (ROOT / "sonicdna.py").read_text(encoding="utf-8")
    return re.search(r'^VERSION = "([^"]+)"', text, re.M).group(1)


def numeric_version(version: str) -> str:
    """Windows version resources need digits only: '0.1.0-beta.1' -> '0.1.0.0'."""
    parts = re.findall(r"\d+", version.split("-", 1)[0])[:4]
    return ".".join((parts + ["0"] * 4)[:4])


def macos_min_version() -> str:
    return os.environ.get("MACOSX_DEPLOYMENT_TARGET") or MACOS_MIN_VERSION


def nuitka_command(platform: str, version: str, output_dir: Path, jobs: int = 4,
                   python: str = sys.executable) -> list[str]:
    cmd = [
        python, "-m", "nuitka",
        "--mode=app-dist" if platform == "darwin" else "--mode=standalone",
        "--enable-plugin=pyside6",
        "--python-flag=no_docstrings",
        "--include-module=sonicdna",
        "--include-package=desktop",
        "--include-package=opentimestamps",
        *[f"--include-data-files=assets/{name}=assets/{name}" for name in ASSETS],
        *[f"--nofollow-import-to={name}" for name in NOFOLLOW],
        "--noinclude-pytest-mode=nofollow",
        "--noinclude-setuptools-mode=nofollow",
        "--assume-yes-for-downloads",
        f"--jobs={jobs}",
        f"--output-dir={output_dir}",
        f"--output-folder-name={NAME}",
        f"--output-filename={NAME}",
        f"--report={output_dir / 'nuitka-report.xml'}",
        "--remove-output",
    ]
    if platform == "darwin":
        cmd += [
            f"--macos-app-name={DISPLAY}",
            f"--macos-signed-app-name={BUNDLE_ID}",
            f"--macos-app-version={version}",
            f"--macos-app-macos-min-version={macos_min_version()}",
            f"--macos-app-icon=assets/{NAME}.icns",
            "--macos-app-mode=gui",
        ]
    else:
        cmd += [
            "--windows-console-mode=disable",
            f"--windows-icon-from-ico=assets/{NAME}.ico",
            "--company-name=ACAS Tools",
            f"--product-name={DISPLAY}",
            f"--file-version={numeric_version(version)}",
            f"--product-version={numeric_version(version)}",
            f"--file-description={DISPLAY}",
        ]
    cmd.append("sonicdna_app.py")
    return cmd


def built_folder(platform: str, output_dir: Path) -> Path:
    # Nuitka names the bundle/folder after the main script.
    return output_dir / ("sonicdna_app.app" if platform == "darwin" else "sonicdna_app.dist")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile Sonic DNA with Nuitka.")
    parser.add_argument("--version", default=app_version())
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build" / "nuitka")
    parser.add_argument("--dist-dir", default=str(ROOT / "dist"))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)

    platform = sys.platform
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd = nuitka_command(platform, args.version, output_dir, args.jobs)
    print("Running:", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        print(f"ERROR: Nuitka failed ({result.returncode})")
        return result.returncode
    candidates = [built_folder(platform, output_dir),
                  output_dir / (f"{NAME}.app" if platform == "darwin" else f"{NAME}.dist"),
                  output_dir / NAME,
                  output_dir / (f"{DISPLAY}.app" if platform == "darwin" else f"{DISPLAY}.dist")]
    built = next((c for c in candidates if c.exists()), None)
    if built is None:
        print(f"ERROR: Nuitka finished but none of {candidates} exists; output dir has: "
              f"{sorted(p.name for p in output_dir.iterdir())}")
        return 1
    if args.dist_dir:
        target = Path(args.dist_dir) / (f"{NAME}.app" if platform == "darwin" else NAME)
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(built), str(target))
        built = target
    print(f"Built: {built}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
