#!/usr/bin/env bash
# ============================================================
# Sonic DNA - build the ONE macOS installer .pkg (CI only; never for release locally):
#   SonicDNA.app          -> /Applications                        (macOS 15+, Apple silicon)
#   Sonic DNA.vst3        -> /Library/Audio/Plug-Ins/VST3         (universal, macOS 11+)
#   Sonic DNA.component   -> /Library/Audio/Plug-Ins/Components   (universal, macOS 11+)
#
#   make_pkg.sh <version> <app> <plugin-dir> <output.pkg>
#
# <app> is the staged (in CI: Developer ID signed, notarised, stapled) SonicDNA.app; <plugin-dir> holds
# VST3/Sonic DNA.vst3 and AU/Sonic DNA.component (in CI: signed by the plugin_macos job). Bundles are
# packaged as they are: this script never re-signs them. The product archive is built UNSIGNED;
# CI then runs `macos_sign.sh sign-pkg` (productsign, Developer ID Installer), `notarize` and
# `verify-pkg`. Modelled on ZENPAN packaging/macos/make-pkg.sh.
# ============================================================
set -euo pipefail

VERSION="${1:?version}"
APP="${2:?SonicDNA.app}"
PLUGINS="${3:?plugin dir with VST3/ and AU/}"
OUTPUT="${4:?output .pkg}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PKGDIR="$REPO_ROOT/packaging/macos"
# Installer compares numeric versions; the full string (with -beta.N) goes in the pages.
PKGVERSION="${VERSION%%-*}"

VST3="$PLUGINS/VST3/Sonic DNA.vst3"
AU="$PLUGINS/AU/Sonic DNA.component"
for b in "$APP" "$VST3" "$AU"; do
    [[ -d "$b" ]] || { echo "make_pkg: missing bundle: $b" >&2; exit 1; }
done

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/approot" "$STAGE/vst3root" "$STAGE/auroot" "$STAGE/pkgs" "$STAGE/resources"
# ditto keeps signatures, symlinks and permissions exactly.
ditto "$APP" "$STAGE/approot/SonicDNA.app"
ditto "$VST3" "$STAGE/vst3root/Sonic DNA.vst3"
ditto "$AU" "$STAGE/auroot/Sonic DNA.component"

# Component plists with BundleIsRelocatable=false: otherwise Installer "upgrades" a copy with the same
# bundle id wherever it finds one (the app and the plug-ins share com.acastools.sonicdna) instead of
# installing to the fixed locations.
component_plist() {
    local root="$1" out="$2"
    pkgbuild --analyze --root "$root" "$out" >/dev/null
    python3 - "$out" <<'PY'
import plistlib, sys
path = sys.argv[1]
with open(path, "rb") as f:
    entries = plistlib.load(f)
for e in entries:
    e["BundleIsRelocatable"] = False
    e["BundleIsVersionChecked"] = False
    e["BundleOverwriteAction"] = "upgrade"
with open(path, "wb") as f:
    plistlib.dump(entries, f)
PY
}

build_component() {
    local name="$1" root="$2" id="$3" location="$4" scripts="$5"
    component_plist "$root" "$STAGE/$name.plist"
    pkgbuild \
        --root "$root" \
        --component-plist "$STAGE/$name.plist" \
        --identifier "$id" \
        --version "$PKGVERSION" \
        --scripts "$scripts" \
        --install-location "$location" \
        "$STAGE/pkgs/$name.pkg"
}

build_component SonicDNA_App  "$STAGE/approot"  com.acastools.sonicdna.pkg.app  /Applications                      "$PKGDIR/scripts/app"
build_component SonicDNA_VST3 "$STAGE/vst3root" com.acastools.sonicdna.pkg.vst3 /Library/Audio/Plug-Ins/VST3       "$PKGDIR/scripts/vst3"
build_component SonicDNA_AU   "$STAGE/auroot"   com.acastools.sonicdna.pkg.au   /Library/Audio/Plug-Ins/Components "$PKGDIR/scripts/au"

cp "$PKGDIR/resources/"*.html "$STAGE/resources/"
for f in "$STAGE/resources/"*.html; do sed -i '' "s/@VERSION@/${VERSION}/g" "$f"; done
sed -e "s/@PKGVERSION@/${PKGVERSION}/g" "$PKGDIR/distribution.xml" > "$STAGE/distribution.xml"

mkdir -p "$(dirname "$OUTPUT")"
productbuild \
    --distribution "$STAGE/distribution.xml" \
    --resources "$STAGE/resources" \
    --package-path "$STAGE/pkgs" \
    "$OUTPUT"
echo "Wrote $OUTPUT (unsigned product archive; CI productsigns it)"
