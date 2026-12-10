"""Fail a release build that ships Sonic DNA's own source or bytecode (CI gate, v1 hardening).

Checks the packaged output folder (Windows ``dist/SonicDNA``, macOS ``dist/SonicDNA.app``):

1. no ``.py``/``.pyc``/``.pyo``/``.pyw`` of Sonic DNA's own code (sonicdna, sonicdna_app,
   desktop, scripts, tests) anywhere in the tree, nor inside any ``.zip`` in it;
2. no PyInstaller bytecode archive (the unhardened fallback must never reach a release);
3. none of Sonic DNA's module docstrings appear in any shipped file (proves compiled + stripped);
4. no dev-only files (tests config, env files, requirements, spec, agent docs);
5. the runtime data the app needs is present (icons).

Usage: python scripts/verify_build_output.py <output folder>     (exit 1 on any finding)
"""

from __future__ import annotations

import ast
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWN_PACKAGES = ("desktop", "scripts", "tests")
OWN_MODULES = ("sonicdna_app", "sonicdna")
SOURCE_SUFFIXES = (".py", ".pyc", ".pyo", ".pyw")
DEV_FILES = {".env", ".env.example", "requirements.txt", "requirements-build.txt", "Sonic DNA.cmd", "sonicdna.cmd",
             "AGENTS.md", "CLAUDE.md", "conftest.py", "pytest.ini", "setup.cfg", "pyproject.toml"}
REQUIRED = ("assets/SonicDNA_logo.png",)
PYINSTALLER_COOKIE = b"MEI\x0c\x0b\x0a\x0b\x0e"
MIN_SENTINEL = 40


def _is_own(parts: tuple[str, ...]) -> bool:
    if not parts or not parts[-1].lower().endswith(SOURCE_SUFFIXES):
        return False
    if len(parts) > 2 and parts[0] == "Contents":                 # macOS bundle: Contents/MacOS/...
        parts = parts[2:]
    if len(parts) == 1:                                           # top level: desktop_app.py, core.pyc
        stem = parts[0].rsplit(".", 1)[0].split(".", 1)[0]        # desktop_app.cpython-311.pyc -> desktop_app
        return stem in OWN_MODULES or stem in OWN_PACKAGES
    return parts[0] in OWN_PACKAGES


def docstring_sentinels(root: Path = ROOT) -> list[str]:
    """First lines of Sonic DNA's own module docstrings; none may survive compilation."""
    found = []
    files = [root / "sonicdna_app.py", root / "sonicdna.py"] + list((root / "desktop").rglob("*.py"))
    for path in files:
        try:
            doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
        except (OSError, SyntaxError, ValueError):
            continue
        line = (doc or "").strip().splitlines()[0] if doc else ""
        if len(line) >= MIN_SENTINEL:
            found.append(line)
    return found


def verify(output: Path, sentinels: list[str] | None = None) -> list[str]:
    problems: list[str] = []
    if not output.is_dir():
        return [f"output folder not found: {output}"]
    needles = [s.encode("utf-8") for s in (docstring_sentinels() if sentinels is None else sentinels)]
    files = [p for p in output.rglob("*") if p.is_file()]
    for path in files:
        rel = path.relative_to(output)
        if _is_own(rel.parts):
            problems.append(f"own source/bytecode shipped: {rel.as_posix()}")
        if path.name in DEV_FILES:
            problems.append(f"dev-only file shipped: {rel.as_posix()}")
        if path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(path) as archive:
                    for name in archive.namelist():
                        if _is_own(tuple(name.split("/"))):
                            problems.append(f"own bytecode inside {rel.as_posix()}: {name}")
            except zipfile.BadZipFile:
                pass
        try:
            data = path.read_bytes()
        except OSError as exc:
            problems.append(f"unreadable: {rel.as_posix()} ({exc})")
            continue
        if PYINSTALLER_COOKIE in data:
            problems.append(f"PyInstaller bytecode archive found in {rel.as_posix()} (unhardened fallback build)")
        for needle in needles:
            if needle in data:
                problems.append(f"Sonic DNA docstring text found in {rel.as_posix()}: {needle[:60]!r}")
                break
    posix = {p.relative_to(output).as_posix() for p in files}
    for need in REQUIRED:
        if not any(name == need or name.endswith("/" + need) for name in posix):
            problems.append(f"required runtime file missing: {need}")
    return problems


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    output = Path(argv[0])
    problems = verify(output)
    if problems:
        print(f"FAIL: {len(problems)} problem(s) in {output}")
        for problem in problems:
            print("  " + problem)
        return 1
    count = sum(1 for p in output.rglob("*") if p.is_file())
    print(f"OK: {output} ({count} files) ships no Sonic DNA .py/.pyc, no PyInstaller archive, "
          f"no Sonic DNA docstrings, no dev files; icons present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
