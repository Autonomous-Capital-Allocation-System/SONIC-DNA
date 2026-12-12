import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import nuitka_build  # noqa: E402
import verify_build_output  # noqa: E402


def test_version_is_read_from_the_engine():
    import sonicdna
    assert nuitka_build.app_version() == sonicdna.VERSION
    assert nuitka_build.numeric_version("0.1.0-beta.1") == "0.1.0.0"


def test_installer_default_version_matches():
    iss = (ROOT / "scripts" / "installer_windows.iss").read_text()
    assert re.search(r'#define AppVersion "([^"]+)"', iss).group(1) == nuitka_build.app_version()


def test_nuitka_command_compiles_our_code_and_ships_icons():
    for platform in ("win32", "darwin"):
        cmd = nuitka_build.nuitka_command(platform, "0.1.0-beta.1", Path("out"))
        assert cmd[-1] == "sonicdna_app.py"
        assert "--include-module=sonicdna" in cmd and "--include-package=desktop" in cmd
        assert "--python-flag=no_docstrings" in cmd
        for name in nuitka_build.ASSETS:
            assert (ROOT / "assets" / name).exists()


def test_output_check_rejects_shipped_source(tmp_path):
    out = tmp_path / "SonicDNA"
    (out / "assets").mkdir(parents=True)
    (out / "assets" / "SonicDNA_logo.png").write_bytes(b"png")
    (out / "SonicDNA.exe").write_bytes(b"MZ compiled")
    assert verify_build_output.verify(out) == []
    (out / "sonicdna.py").write_text("source leak")
    assert verify_build_output.verify(out)


def test_plugin_version_matches_the_engine():
    import sonicdna
    cmake = (ROOT / "plugin" / "CMakeLists.txt").read_text()
    full = re.search(r'set\(SONICDNA_VERSION_STRING "([^"]+)"\)', cmake).group(1)
    numeric = re.search(r"project\(SonicDNAPlugin VERSION ([0-9.]+)", cmake).group(1)
    assert full == sonicdna.VERSION
    assert numeric == full.split("-")[0]
