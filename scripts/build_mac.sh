#!/usr/bin/env bash
# ============================================================
# Sonic DNA - macOS build (runs in GitHub Actions; never build releases locally)
# Produces: dist/SonicDNA_Mac_<version>.dmg
#   SONICDNA_BUILD_STAGE=app        clean + Nuitka build + check + stage dist/SonicDNA_Stage/SonicDNA.app
#   SONICDNA_BUILD_STAGE=installer  create the DMG from the staged app only
# ============================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

PYTHON_BIN="${SONICDNA_PYTHON:-$REPO_ROOT/.venv-build/bin/python}"
BUILD_STAGE="${SONICDNA_BUILD_STAGE:-all}"
MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-15.0}"
export MACOSX_DEPLOYMENT_TARGET
VERSION="${1:-$("$PYTHON_BIN" -c 'import sys; sys.path.insert(0, "scripts"); from nuitka_build import app_version; print(app_version())')}"
DIST_DIR="$REPO_ROOT/dist"
STAGE_DIR="$DIST_DIR/SonicDNA_Stage"
DMG_OUT="$DIST_DIR/SonicDNA_Mac_${VERSION}.dmg"

if ! "$PYTHON_BIN" -c 'import PySide6, nuitka' 2>/dev/null; then
    echo "The build environment is missing PySide6 or Nuitka."
    exit 1
fi

echo "=========================================="
echo "  Sonic DNA Mac Build  v${VERSION}"
echo "=========================================="

if [[ "$BUILD_STAGE" == "installer" ]]; then
    test -d "$STAGE_DIR/SonicDNA.app" || { echo "Installer stage needs $STAGE_DIR/SonicDNA.app from the app stage"; exit 1; }
else
    echo "[1/4] Cleaning previous build..."
    rm -rf "$DIST_DIR" build/
    mkdir -p "$STAGE_DIR"
    echo "[2/4] Building SonicDNA.app (Nuitka)..."
    "$PYTHON_BIN" scripts/nuitka_build.py --version "$VERSION" --output-dir build/nuitka --dist-dir "$DIST_DIR" --jobs 4
    test -d "$DIST_DIR/SonicDNA.app" || { echo "dist/SonicDNA.app was not produced"; exit 1; }
    echo "[3/4] Checking the output ships no Sonic DNA source or bytecode..."
    "$PYTHON_BIN" scripts/verify_build_output.py "$DIST_DIR/SonicDNA.app"
    cp -R "$DIST_DIR/SonicDNA.app" "$STAGE_DIR/"
fi

if [[ "$BUILD_STAGE" == "app" ]]; then
    echo "App stage complete: $STAGE_DIR/SonicDNA.app is ready for signing and the installer stage."
    exit 0
fi

echo "[4/4] Creating DMG..."
if command -v create-dmg &>/dev/null; then
    create-dmg \
        --volname "Sonic DNA ${VERSION}" \
        --window-pos 200 120 \
        --window-size 600 400 \
        --icon-size 128 \
        --icon "SonicDNA.app" 150 185 \
        --hide-extension "SonicDNA.app" \
        --app-drop-link 450 185 \
        --no-internet-enable \
        "$DMG_OUT" \
        "$STAGE_DIR/"
else
    hdiutil create -volname "Sonic DNA ${VERSION}" -srcfolder "$STAGE_DIR" -ov -format UDZO "$DMG_OUT"
fi
echo "Done: $DMG_OUT"
