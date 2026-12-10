"""List the Windows files a Nuitka build must Authenticode-sign (same file in every ACAS Python app).

What we sign is what we own: the product executable(s) Nuitka produced, plus any compiled extension
module (``.pyd``) or DLL built from our own packages. Third-party runtime files (python3xx.dll,
Qt/PySide6, OpenSSL, cryptography, ...) are left with their vendors' signatures (or none); signing
them with our certificate would vouch for code we did not write.

Nuitka standalone links our own modules into the main executable, so normally the list is just the
exe(s); the extension-module rule is there so a future ``--module``/split build is still covered.

Usage (prints a comma-separated list of absolute paths; ``--github-output NAME`` also writes it as
a step output for the Artifact Signing action's ``files:`` input):

    python scripts/ci/sign_targets.py --dist dist/FOUNDRY --exe FOUNDRY.exe [--exe X.exe]
                                      [--repo .] [--github-output files]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

EXTENSIONS = (".pyd", ".dll")


def own_top_level_names(repo: Path) -> set[str]:
    """Our import roots: top-level packages (dirs with __init__.py) and top-level modules."""
    names = set()
    for entry in repo.iterdir():
        if entry.name.startswith((".", "_")) or entry.name in {"tests", "scripts", "build", "dist"}:
            continue
        if entry.is_dir() and (entry / "__init__.py").is_file():
            names.add(entry.name.lower())
        elif entry.is_file() and entry.suffix == ".py":
            names.add(entry.stem.lower())
    return names


def sign_targets(dist: Path, exes: list[str], repo: Path) -> list[Path]:
    targets: list[Path] = []
    for exe in exes:
        path = dist / exe
        if not path.is_file():
            raise SystemExit(f"expected executable is missing: {path}")
        targets.append(path.resolve())
    own = own_top_level_names(repo)
    for path in sorted(dist.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue
        rel = path.relative_to(dist)
        # Nuitka places an extension module either under its package folder (core/x.pyd) or at the
        # top level with a dotted name (core.x.pyd).
        root = rel.parts[0] if len(rel.parts) > 1 else rel.name.split(".")[0]
        if root.lower() in own and path.resolve() not in targets:
            targets.append(path.resolve())
    return targets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--exe", action="append", required=True, help="executable name inside --dist")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--github-output", metavar="NAME")
    args = parser.parse_args(argv)

    targets = sign_targets(args.dist, args.exe, args.repo.resolve())
    joined = ",".join(str(t) for t in targets)
    for target in targets:
        print(f"sign: {target}", file=sys.stderr)
    print(joined)
    if args.github_output:
        out = os.environ.get("GITHUB_OUTPUT")
        if not out:
            raise SystemExit("--github-output needs GITHUB_OUTPUT (GitHub Actions)")
        with open(out, "a", encoding="utf-8") as handle:
            handle.write(f"{args.github_output}={joined}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
