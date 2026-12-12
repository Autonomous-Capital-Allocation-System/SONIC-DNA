"""ACAS Update Protocol v1 client for Python desktop apps (vendor this package).

check() -> download() -> install_*() on restart. Never opens a browser. The feed is
verified with Ed25519 before any field is trusted; the installer's size and SHA-256
must match before it is kept. See acas-licensing/updates/UPDATE-PROTOCOL.md.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import os
import platform as _platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

FORMAT = "acas-update-v1"
KEY_ID = "acas-update-2026"
UPDATE_PUBLIC_KEY_B64 = "gpxj6lPR1Yl/xDUXwWQ37jVzSJUo5Og/fjP7DxZBKjo="
MAX_FEED_BYTES = 256 * 1024
MAX_ARTIFACT_BYTES = 1536 * 1024 * 1024
KINDS = ("installer", "pkg", "dmg", "app-zip", "exe")
ALLOWED_HOSTS = ("github.com", "objects.githubusercontent.com", "acasintelligence.com")
FEED_HOSTS = ALLOWED_HOSTS + ("raw.githubusercontent.com",)
ORG = "Autonomous-Capital-Allocation-System"


class UpdateError(Exception):
    """Plain-language reason an update can't be used. Safe to show."""


SAVE_FAILED = ("Could not save the update on this computer. Check that the disk has free space "
               "and that the app's data folder can be written, then try again.")


def feed_url(repo: str) -> str:
    return f"https://raw.githubusercontent.com/{ORG}/{repo}-Updates/main/v1/latest.json"


# ------------------------------------------------------------------ versions
_SEMVER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?")


def version_key(value: str) -> tuple:
    m = _SEMVER.fullmatch(str(value).strip())
    if not m:
        raise UpdateError(f"Invalid version: {value!r}")
    core = tuple(int(m.group(i)) for i in (1, 2, 3))
    pre = m.group(4)
    if pre is None:
        return core + (1, ())
    return core + (0, tuple((0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in pre.split(".")))


def is_newer(candidate: str, current: str) -> bool:
    return version_key(candidate) > version_key(current)


# ------------------------------------------------------------------ feed
@dataclass(frozen=True)
class Update:
    version: str
    notes_url: str
    url: str
    sha256: str
    size: int
    kind: str


def _host_ok(url: str, hosts=ALLOWED_HOSTS) -> bool:
    p = urlparse(url)
    h = (p.hostname or "").lower()
    return p.scheme == "https" and any(h == x or h.endswith("." + x) for x in hosts)


def verify_envelope(raw: bytes, public_key_b64: str = UPDATE_PUBLIC_KEY_B64, key_id: str = KEY_ID) -> dict:
    if len(raw) > MAX_FEED_BYTES:
        raise UpdateError("Update feed is too large.")
    try:
        env = json.loads(raw.decode("utf-8"))
        if env.get("format") != FORMAT or env.get("algorithm") != "ed25519":
            raise UpdateError("Update feed format is not supported.")
        if env.get("key_id") != key_id:
            raise UpdateError("Update feed is signed with an unknown key.")
        body = base64.b64decode(str(env["payload"]), validate=True)
        sig = base64.b64decode(str(env["signature"]), validate=True)
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64, validate=True)).verify(sig, body)
        payload = json.loads(body.decode("utf-8"))
    except UpdateError:
        raise
    except (KeyError, AttributeError, ValueError, binascii.Error, InvalidSignature, UnicodeDecodeError) as exc:
        raise UpdateError("Update feed failed its signature check.") from exc
    if not isinstance(payload, dict):
        raise UpdateError("Update feed is not valid.")
    return payload


def current_platform() -> str:
    if sys.platform == "win32":
        return "windows-x64"
    if sys.platform == "darwin":
        return "macos-arm64" if _platform.machine().lower() in ("arm64", "aarch64") else "macos-x64"
    return "linux-x64"


def select_update(payload: dict, product: str, current_version: str, platform: Optional[str] = None) -> Optional[Update]:
    if payload.get("product") != product:
        raise UpdateError("Update feed is for a different product.")
    version = str(payload.get("version", ""))
    if not is_newer(version, current_version):
        return None
    platform = platform or current_platform()
    keys = [platform] + (["macos-universal"] if platform.startswith("macos-") and platform != "macos-universal" else [])
    arts = payload.get("artifacts") or {}
    art = next((arts[k] for k in keys if isinstance(arts.get(k), dict)), None)
    if art is None:
        raise UpdateError("This update is not available for your computer yet.")
    sha, size, kind, url = str(art.get("sha256", "")).lower(), art.get("size"), str(art.get("kind", "")), str(art.get("url", ""))
    notes = str(payload.get("notes_url", ""))
    if (not re.fullmatch(r"[0-9a-f]{64}", sha) or not isinstance(size, int) or not 0 < size <= MAX_ARTIFACT_BYTES
            or kind not in KINDS or not _host_ok(url) or not _host_ok(notes)):
        raise UpdateError("Update feed entry is not valid.")
    return Update(version, notes, url, sha, size, kind)


def _open(url: str, timeout: float, hosts=ALLOWED_HOSTS):
    if not _host_ok(url, hosts):
        raise UpdateError("Update address is not allowed.")
    req = urllib.request.Request(url, headers={"User-Agent": "ACAS-Updater/1"})
    resp = urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - https + host allow-list above
    if urlparse(resp.geturl()).scheme != "https":
        resp.close()
        raise UpdateError("Update download was redirected to an insecure address.")
    return resp


OFFLINE = "Could not reach the update service. Check your internet connection and try again."


def _service_error(exc: OSError, what: str = "update service") -> UpdateError:
    """A network failure as a showable message: the server answered with an error (HTTP 4xx/5xx,
    e.g. a feed or file that isn't published) is not the same as having no connection."""
    if isinstance(exc, urllib.error.HTTPError):
        return UpdateError(f"The {what} had a problem (HTTP {exc.code}). Please try again later.")
    return UpdateError(OFFLINE)


def check(product: str, repo: str, current_version: str, *, url: Optional[str] = None,
          public_key_b64: str = UPDATE_PUBLIC_KEY_B64, timeout: float = 8) -> Optional[Update]:
    """Returns an Update, or None when current. Raises UpdateError with a showable message."""
    try:
        with _open(url or feed_url(repo), timeout, FEED_HOSTS) as r:
            raw = r.read(MAX_FEED_BYTES + 1)
    except UpdateError:
        raise
    except OSError as exc:  # HTTPError, URLError, timeouts, TLS and connection resets
        raise _service_error(exc) from exc
    return select_update(verify_envelope(raw, public_key_b64), product, current_version)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def download(update: Update, data_dir: Path, progress: Optional[Callable[[int, int], None]] = None,
             cancelled: Optional[Callable[[], bool]] = None, timeout: float = 60) -> Path:
    """Download + verify into data_dir/updates/<version>/. Never runs it.

    Errors are UpdateError with a showable message that says which side failed: this
    computer (SAVE_FAILED: disk full, folder not writable), the server (HTTP status), or
    the connection (OFFLINE). Nothing partial is left behind.
    """
    target_dir = Path(data_dir) / "updates" / update.version
    name = Path(urlparse(update.url).path).name or "update.bin"
    target = target_dir / name
    # One exclusive create, not tempfile.mkstemp: on Windows mkstemp retries PermissionError
    # thousands of times in a folder the user can't write (it looked like a hang).
    partial = target_dir / f".{name}.{os.getpid()}.{secrets.token_hex(4)}.partial"
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        if target.is_file() and target.stat().st_size == update.size and file_sha256(target) == update.sha256:
            return target
        fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    except OSError as exc:
        raise UpdateError(SAVE_FAILED) from exc
    try:
        h, got = hashlib.sha256(), 0
        with os.fdopen(fd, "wb") as out:
            try:
                resp = _open(update.url, timeout)
            except UpdateError:
                raise
            except OSError as exc:
                raise _service_error(exc, "update download") from exc
            with resp:
                while True:
                    try:
                        chunk = resp.read(1024 * 1024)
                    except OSError as exc:
                        raise _service_error(exc, "update download") from exc
                    if not chunk:
                        break
                    if cancelled and cancelled():
                        raise UpdateError("Download cancelled.")
                    got += len(chunk)
                    if got > update.size:
                        raise UpdateError("The download was larger than expected and was discarded.")
                    out.write(chunk)
                    h.update(chunk)
                    if progress:
                        progress(got, update.size)
        if got != update.size or h.hexdigest() != update.sha256:
            raise UpdateError("The download failed its integrity check and was discarded. Please try again.")
        partial.replace(target)
        return target
    except OSError as exc:  # every network error was mapped above: what's left is this computer's disk
        raise UpdateError(SAVE_FAILED) from exc
    finally:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass


# ------------------------------------------------------------------ install (call as the app quits)
def windows_inno_script(pid: int, relaunch: bool) -> str:
    """The hand-off batch script. Pure ASCII: the paths travel in environment variables
    (ACAS_UPDATE_INSTALLER / ACAS_UPDATE_RELAUNCH), because cmd.exe reads a .cmd file in
    the OEM code page and would mangle a non-ASCII profile or install path.

    The wait uses ping, not timeout (timeout needs console input), and no pipe: a
    tasklist|find pipeline died or hung when the script was started from a GUI
    (windowless) app, so tasklist writes to a file that find then reads. The tools are
    called by full path so a PATH with Git's or MSYS's find/ping ahead of System32 can't
    turn the wait into a no-op.
    """
    lines = [
        "@echo off",
        ":wait",
        rf'"%SystemRoot%\System32\tasklist.exe" /NH /FI "PID eq {pid}" >"%~dpn0.pid" 2>NUL',
        rf'"%SystemRoot%\System32\find.exe" " {pid} " "%~dpn0.pid" >NUL 2>NUL',
        "if not errorlevel 1 (",
        r'  "%SystemRoot%\System32\PING.EXE" -n 2 127.0.0.1 >NUL',
        "  goto wait",
        ")",
        '"%ACAS_UPDATE_INSTALLER%" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS',
    ]
    if relaunch:
        lines.append('start "" "%ACAS_UPDATE_RELAUNCH%"')
    lines.append('del "%~dpn0.pid" 2>NUL')
    lines.append('(goto) 2>NUL & del "%~f0"')
    return "\r\n".join(lines) + "\r\n"


def install_windows_inno(installer: Path, relaunch_exe: Optional[Path] = None) -> None:
    """Run a verified Inno Setup installer silently, detached, after this process exits.

    A tiny cmd script waits for our PID to go, runs the installer with
    /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS, then relaunches the app.
    The script gets its own hidden console (CREATE_NO_WINDOW, not DETACHED_PROCESS) so
    tasklist/find/ping work when the caller is a GUI app with no console of its own.
    """
    pid = os.getpid()
    script = Path(tempfile.gettempdir()) / f"acas-update-{pid}.cmd"
    script.write_text(windows_inno_script(pid, bool(relaunch_exe)), encoding="ascii", newline="")
    env = dict(os.environ)
    env["ACAS_UPDATE_INSTALLER"] = str(installer)
    if relaunch_exe:
        env["ACAS_UPDATE_RELAUNCH"] = str(relaunch_exe)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(["cmd", "/d", "/c", str(script)], creationflags=flags, env=env, close_fds=True,  # noqa: S603,S607
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     cwd=tempfile.gettempdir())


def _codesign_team(app: Path) -> Optional[str]:
    try:
        out = subprocess.run(["codesign", "-dv", "--verbose=2", str(app)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"TeamIdentifier=(\S+)", out.stderr)
    return m.group(1) if m and m.group(1) != "not" else None


def install_macos_dmg(dmg: Path, installed_app: Path) -> None:
    """Swap the whole .app from a verified DMG after this process exits, then relaunch.

    If the running app is Developer-ID signed, the new app must pass codesign/spctl and
    carry the same Team ID; the whole bundle is replaced, never a file inside it.
    """
    mount = Path(tempfile.mkdtemp(prefix="acas-update-"))
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mount), str(dmg)],
                   check=True, capture_output=True, timeout=120)
    try:
        apps = [p for p in mount.iterdir() if p.suffix == ".app"]
        if len(apps) != 1:
            raise UpdateError("The update disk image does not contain exactly one app.")
        staged = Path(tempfile.mkdtemp(prefix="acas-staged-")) / apps[0].name
        subprocess.run(["ditto", str(apps[0]), str(staged)], check=True, capture_output=True, timeout=600)
    finally:
        subprocess.run(["hdiutil", "detach", str(mount), "-quiet"], capture_output=True, timeout=60)
    team = _codesign_team(installed_app)
    if team:
        ok = subprocess.run(["codesign", "--verify", "--deep", "--strict", str(staged)], capture_output=True).returncode == 0
        ok = ok and subprocess.run(["spctl", "--assess", "--type", "execute", str(staged)], capture_output=True).returncode == 0
        if not ok or _codesign_team(staged) != team:
            shutil.rmtree(staged.parent, ignore_errors=True)
            raise UpdateError("The update is not signed by ACAS and was not installed.")
    pid = os.getpid()
    script = (f"while kill -0 {pid} 2>/dev/null; do sleep 1; done; "
              f"rm -rf {shlex_quote(installed_app)}.old; mv {shlex_quote(installed_app)} {shlex_quote(installed_app)}.old && "
              f"mv {shlex_quote(staged)} {shlex_quote(installed_app)} && rm -rf {shlex_quote(installed_app)}.old; "
              f"open {shlex_quote(installed_app)}")
    subprocess.Popen(["/bin/sh", "-c", script], start_new_session=True, close_fds=True)  # noqa: S603


def shlex_quote(p) -> str:
    import shlex
    return shlex.quote(str(p))


# ------------------------------------------------------------------ once-a-day check state
# <data_dir>/update-state.json = {"auto": bool, "last": epoch seconds}. Policy, shared by every app:
# - Any automatic check that ran (found an update, found none, or failed) calls mark_checked(), so a
#   failed check counts as the day's check: offline users and a missing feed aren't retried hourly.
# - A damaged file means defaults (auto on, never checked) instead of an exception in a timer.
# - A stamp in the future (the clock was ahead when it was written) never blocks checks.
CHECK_INTERVAL = 24 * 3600


def _state_path(data_dir: Path) -> Path:
    return Path(data_dir) / "update-state.json"


def _state(data_dir: Path) -> dict:
    try:
        state = json.loads(_state_path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _write_state(data_dir: Path, state: dict) -> None:
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    _state_path(data_dir).write_text(json.dumps(state), encoding="utf-8")


def _enabled(state: dict) -> bool:
    value = state.get("auto", True)
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no", "off", "")
    return bool(value)


def _last_checked(state: dict) -> float:
    try:
        last = float(state.get("last", 0))
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return last if math.isfinite(last) else 0.0


def auto_check_enabled(data_dir: Path) -> bool:
    return _enabled(_state(data_dir))


def set_auto_check_enabled(data_dir: Path, enabled: bool) -> None:
    """Save the user's choice. Raises OSError when the data folder can't be written."""
    s = _state(data_dir)
    s["auto"] = bool(enabled)
    _write_state(data_dir, s)


def auto_check_due(data_dir: Path, now: Optional[float] = None) -> bool:
    s = _state(data_dir)
    if not _enabled(s):
        return False
    now = time.time() if now is None else now
    last = _last_checked(s)
    return last > now or now - last >= CHECK_INTERVAL


def mark_checked(data_dir: Path, now: Optional[float] = None) -> None:
    """Record that a check ran. Best effort: a folder that can't be written only means an extra check."""
    s = _state(data_dir)
    s["last"] = time.time() if now is None else now
    try:
        _write_state(data_dir, s)
    except OSError:
        pass
