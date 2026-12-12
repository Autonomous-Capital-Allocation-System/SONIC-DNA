"""Sonic DNA's side of the ACAS Update Protocol v1 (shared client vendored as desktop/acas_update.py,
byte-identical to SURFACE's core/acas_client/update.py; do not edit it here).

check() -> download() in the background -> "Restart to update" -> install_and_restart().
The feed (SONIC-DNA-Updates/main/v1/latest.json) is Ed25519-verified with the catalogue key
before any field is trusted, and the installer's size and SHA-256 must match before it is kept.
Nothing here opens a browser or installs without a click.
Windows: the Inno installer runs silently after Sonic DNA exits, then Sonic DNA reopens.
Mac: the verified .pkg (app + plug-ins) opens in Installer and Sonic DNA quits.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional

from desktop import acas_update
from desktop.store import data_dir

PRODUCT = "SONICDNA"
REPO = "SONIC-DNA"
FEED_URL = acas_update.feed_url(REPO)
URL_ENV = "SONICDNA_UPDATE_MANIFEST_URL"
UpdateError = acas_update.UpdateError
Update = acas_update.Update


def _current() -> str:
    from sonicdna import VERSION
    return VERSION


def check(url: Optional[str] = None, current_version: Optional[str] = None) -> Optional[Update]:
    """The newer update for this computer, or None. Raises UpdateError (safe to show)."""
    return acas_update.check(PRODUCT, REPO, current_version or _current(),
                             url=url or os.environ.get(URL_ENV) or None)


def download(update: Update, progress: Optional[Callable[[int, int], None]] = None) -> Path:
    """Download + verify into <data dir>/updates/<version>/. Never runs it."""
    return acas_update.download(update, data_dir(), progress=progress)


def auto_check_due() -> bool:
    return acas_update.auto_check_due(data_dir())


def mark_checked() -> None:
    acas_update.mark_checked(data_dir())


def auto_check_enabled() -> bool:
    return acas_update.auto_check_enabled(data_dir())


def set_auto_check_enabled(enabled: bool) -> None:
    acas_update.set_auto_check_enabled(data_dir(), enabled)


def is_frozen() -> bool:
    """True in the installed (Nuitka-compiled) app; a source checkout has nothing to replace."""
    # Nuitka sets a __compiled__ global; .standalone is True in the shipped app (same test as SURFACE).
    return bool(getattr(globals().get("__compiled__"), "standalone", False))


def can_install(installer: Path) -> bool:
    if not is_frozen():
        return False
    suffix = installer.suffix.lower()
    return (sys.platform == "win32" and suffix == ".exe") or (sys.platform == "darwin" and suffix == ".pkg")


def install_and_restart(installer: Path) -> None:
    """Hand the verified installer over. The caller quits the app right after this returns."""
    if not can_install(installer):
        raise UpdateError("This copy of Sonic DNA can't install updates itself. "
                          f"Run the installer by hand: {installer}")
    if sys.platform == "win32":
        acas_update.install_windows_inno(installer, relaunch_exe=Path(sys.executable))
    else:
        subprocess.Popen(["/usr/bin/open", "-a", "Installer", str(installer)], close_fds=True)  # noqa: S603
