#!/usr/bin/env python3
"""Verify the Mach-O binaries we ship run on the macOS we claim to support.

Scans every Mach-O file (thin or universal/fat) under the given paths - an .app
bundle, a folder, or single binaries - and fails when:

* any architecture slice declares a minimum macOS (LC_BUILD_VERSION minos, or the
  older LC_VERSION_MIN_MACOSX) newer than the allowed maximum, or
* a file lacks one of the required architectures (--require-arch, repeatable).

The allowed maximum is --max-minos, or the bundle's Info.plist
LSMinimumSystemVersion when --plist is given (both given: they must agree, so the
plist and the build's MACOSX_DEPLOYMENT_TARGET cannot drift apart).

Pure standard library, so it runs on any CI runner (and is unit-testable on
Windows/Linux against extracted wheels). Shared helper: keep identical copies in
FOUNDRY, CADENCE, SURFACE, CyberShade and Quietwire (scripts/ci/).
"""
from __future__ import annotations

import argparse
import os
import plistlib
import struct
import sys

LC_VERSION_MIN_MACOSX = 0x24
LC_BUILD_VERSION = 0x32
PLATFORM_MACOS = 1
PLATFORM_MACCATALYST = 6

CPU_NAMES = {
    0x01000007: "x86_64",
    0x0100000C: "arm64",
    0x0200000C: "arm64_32",
    0x00000007: "i386",
    0x0000000C: "arm",
}
THIN_MAGICS = {
    b"\xcf\xfa\xed\xfe": ("<", True),   # MH_MAGIC_64, little endian
    b"\xce\xfa\xed\xfe": ("<", False),  # MH_MAGIC
    b"\xfe\xed\xfa\xcf": (">", True),   # MH_CIGAM_64
    b"\xfe\xed\xfa\xce": (">", False),  # MH_CIGAM
}
FAT_MAGIC = 0xCAFEBABE
FAT_MAGIC_64 = 0xCAFEBABF


def parse_version(text: str) -> tuple[int, int, int]:
    parts = [int(p) for p in str(text).strip().split(".") if p != ""]
    if not parts or len(parts) > 3:
        raise ValueError(f"not a macOS version: {text!r}")
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)  # type: ignore[return-value]


def fmt_version(v: tuple[int, int, int]) -> str:
    return f"{v[0]}.{v[1]}" + (f".{v[2]}" if v[2] else "")


def _decode(packed: int) -> tuple[int, int, int]:
    return (packed >> 16, (packed >> 8) & 0xFF, packed & 0xFF)


def _thin_slice(data: bytes, offset: int) -> dict | None:
    """Return {'arch', 'minos'} for a thin Mach-O starting at offset, else None."""
    magic = data[offset:offset + 4]
    if magic not in THIN_MAGICS:
        return None
    endian, is64 = THIN_MAGICS[magic]
    header_size = 32 if is64 else 28
    if len(data) < offset + header_size:
        return None
    cputype, _sub, _ftype, ncmds, _sizeofcmds = struct.unpack_from(endian + "iIIII", data, offset + 4)
    arch = CPU_NAMES.get(cputype & 0xFFFFFFFF, f"cpu{cputype & 0xFFFFFFFF:#x}")
    minos = None
    platform = None
    pos = offset + header_size
    for _ in range(ncmds):
        if pos + 8 > len(data):
            break
        cmd, cmdsize = struct.unpack_from(endian + "II", data, pos)
        if cmdsize < 8:
            break
        if cmd == LC_BUILD_VERSION and pos + 16 <= len(data):
            plat, packed = struct.unpack_from(endian + "II", data, pos + 8)
            if plat in (PLATFORM_MACOS, PLATFORM_MACCATALYST) or minos is None:
                platform, minos = plat, _decode(packed)
        elif cmd == LC_VERSION_MIN_MACOSX and pos + 12 <= len(data) and minos is None:
            (packed,) = struct.unpack_from(endian + "I", data, pos + 8)
            platform, minos = PLATFORM_MACOS, _decode(packed)
        pos += cmdsize
    return {"arch": arch, "minos": minos, "platform": platform}


def macho_slices(path: str) -> list[dict] | None:
    """Slices of a Mach-O file, or None when the file is not Mach-O."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(8)
            if len(head) < 8:
                return None
            magic = struct.unpack(">I", head[:4])[0]
            if head[:4] not in THIN_MAGICS and magic not in (FAT_MAGIC, FAT_MAGIC_64):
                return None
            fh.seek(0)
            data = fh.read()
    except OSError:
        return None
    if data[:4] in THIN_MAGICS:
        s = _thin_slice(data, 0)
        return [s] if s else None
    nfat = struct.unpack_from(">I", data, 4)[0]
    # 0xCAFEBABE is also a Java class file magic; a real fat header has few slices.
    if nfat == 0 or nfat > 16:
        return None
    slices = []
    entry = 20 if magic == FAT_MAGIC else 32
    for i in range(nfat):
        base = 8 + i * entry
        if magic == FAT_MAGIC:
            _cpu, _sub, off, _size, _align = struct.unpack_from(">iiIII", data, base)
        else:
            _cpu, _sub, off, _size, _align, _res = struct.unpack_from(">iiQQII", data, base)
        s = _thin_slice(data, off)
        if s is None:
            return None
        slices.append(s)
    return slices


def iter_files(paths: list[str]):
    for root in paths:
        if os.path.isfile(root):
            yield root
            continue
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                full = os.path.join(dirpath, name)
                if not os.path.islink(full):
                    yield full


def read_plist_minimum(plist_path: str) -> tuple[int, int, int]:
    with open(plist_path, "rb") as fh:
        info = plistlib.load(fh)
    value = info.get("LSMinimumSystemVersion")
    if not value:
        raise SystemExit(f"FAIL: {plist_path} has no LSMinimumSystemVersion")
    return parse_version(value)


def check(paths, max_minos, require_archs) -> tuple[int, list[str]]:
    problems: list[str] = []
    count = 0
    highest = None
    for path in iter_files(paths):
        slices = macho_slices(path)
        if slices is None:
            continue
        count += 1
        archs = [s["arch"] for s in slices]
        for need in require_archs:
            if need not in archs:
                problems.append(f"{path}: missing {need} (has {', '.join(archs)})")
        for s in slices:
            if s["minos"] is None:
                continue
            if highest is None or s["minos"] > highest[0]:
                highest = (s["minos"], path, s["arch"])
            if s["minos"] > max_minos:
                problems.append(
                    f"{path} [{s['arch']}]: minos {fmt_version(s['minos'])} > allowed {fmt_version(max_minos)}"
                )
    if highest:
        print(f"highest minos found: {fmt_version(highest[0])} ({highest[1]} [{highest[2]}])")
    return count, problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+", help=".app bundles, folders or binaries to scan")
    ap.add_argument("--max-minos", help="highest allowed minimum macOS, e.g. 13.0")
    ap.add_argument("--plist", help="Info.plist whose LSMinimumSystemVersion is the allowed maximum")
    ap.add_argument("--require-arch", action="append", default=[], help="arch every Mach-O must contain")
    ap.add_argument("--min-files", type=int, default=1, help="fail if fewer Mach-O files are found")
    args = ap.parse_args(argv)

    limit = parse_version(args.max_minos) if args.max_minos else None
    if args.plist:
        plist_min = read_plist_minimum(args.plist)
        print(f"{args.plist}: LSMinimumSystemVersion {fmt_version(plist_min)}")
        if limit is not None and plist_min != limit:
            print(f"FAIL: LSMinimumSystemVersion {fmt_version(plist_min)} != deployment target {fmt_version(limit)}")
            return 1
        limit = plist_min
    if limit is None:
        ap.error("give --max-minos and/or --plist")

    for p in args.paths:
        if not os.path.exists(p):
            print(f"FAIL: {p} does not exist")
            return 1
    count, problems = check(args.paths, limit, args.require_arch)
    print(f"scanned {count} Mach-O file(s); allowed minos <= {fmt_version(limit)}; "
          f"required archs: {', '.join(args.require_arch) or '(none)'}")
    if count < args.min_files:
        print(f"FAIL: expected at least {args.min_files} Mach-O file(s), found {count}")
        return 1
    if problems:
        for line in problems[:200]:
            print(f"FAIL: {line}")
        if len(problems) > 200:
            print(f"... and {len(problems) - 200} more")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
