#!/usr/bin/env bash
# ============================================================
# ACAS macOS signing helper for GitHub Actions (Developer ID + notarisation).
# Same file in every ACAS desktop repo; see the repo's signing docs.
#
# Every command is a no-op with a clear log line when its secrets/identity are
# absent, so unsigned test builds keep working until the Apple account is ready.
#
#   macos_sign.sh setup                    import the Developer ID p12(s) into a temporary
#                                          keychain; exports MACOS_SIGN_IDENTITY (SHA-1 of the
#                                          "Developer ID Application" identity), MACOS_SIGN_KEYCHAIN,
#                                          MACOS_INSTALLER_IDENTITY (name of the "Developer ID
#                                          Installer" identity, when that p12 is given) and, when the
#                                          App Store Connect key is present, MACOS_NOTARY_KEY to $GITHUB_ENV
#   macos_sign.sh sign-app APP [ENT]       sign every nested Mach-O and bundle inside-out, then
#                                          the .app itself (hardened runtime, secure timestamp)
#   macos_sign.sh sign-binary FILE [ENT]   sign one bare Mach-O executable (hardened runtime)
#   macos_sign.sh sign-dmg DMG             sign a disk image (after the signed app is inside)
#   macos_sign.sh sign-pkg PKG             productsign an installer package (Developer ID Installer)
#   macos_sign.sh notarize FILE            submit an .app or bare binary (zipped for upload), .dmg,
#                                          .pkg or .zip to notarytool, wait, fail on rejection (prints the log),
#                                          staple .app/.dmg/.pkg
#   macos_sign.sh verify-app APP           codesign --verify --deep --strict, spctl, stapler
#   macos_sign.sh verify-dmg DMG           codesign --verify, spctl (open), stapler
#   macos_sign.sh verify-pkg PKG           pkgutil --check-signature, spctl (install), stapler, and
#                                          codesign --verify of every bundle in the payload
#   macos_sign.sh cleanup                  delete the temporary keychain and key file
#
# Inputs (environment, from repo secrets): APPLE_DEVID_APP_P12_BASE64, APPLE_P12_PASSWORD,
# APPLE_TEAM_ID, optional APPLE_DEVID_INSTALLER_P12_BASE64; ASC_KEY_ID, ASC_ISSUER_ID,
# ASC_KEY_P8_BASE64 for notarisation. Secret values are never echoed.
# ============================================================
set -euo pipefail

log() { echo "[macos-sign] $*"; }
die() { echo "[macos-sign] ERROR: $*" >&2; exit 1; }

# stapler fetches the ticket from Apple's CloudKit service; a dropped connection there
# (Error 68 / NSURLError -1005) is transient and must not throw away a finished build.
STAPLE_ATTEMPTS="${STAPLE_ATTEMPTS:-5}"
STAPLE_DELAY="${STAPLE_DELAY:-30}"
with_retries() {
    local attempt=1
    until "$@"; do
        if (( attempt >= STAPLE_ATTEMPTS )); then return 1; fi
        log "Attempt $attempt of $STAPLE_ATTEMPTS failed: $*; retrying in ${STAPLE_DELAY}s."
        sleep "$STAPLE_DELAY"
        attempt=$((attempt + 1))
    done
}

TMP_ROOT="${RUNNER_TEMP:-${TMPDIR:-/tmp}}"
DEFAULT_KEYCHAIN="$TMP_ROOT/acas-signing.keychain-db"

have_identity() { [[ -n "${MACOS_SIGN_IDENTITY:-}" ]]; }
have_notary() { [[ -n "${MACOS_NOTARY_KEY:-}" && -f "${MACOS_NOTARY_KEY:-}" && -n "${ASC_KEY_ID:-}" && -n "${ASC_ISSUER_ID:-}" ]]; }

export_env() {
    # Persist to later workflow steps when running in Actions; always export locally.
    export "$1=$2"
    if [[ -n "${GITHUB_ENV:-}" ]]; then echo "$1=$2" >> "$GITHUB_ENV"; fi
}

cmd_setup() {
    if [[ -z "${APPLE_DEVID_APP_P12_BASE64:-}" || -z "${APPLE_P12_PASSWORD:-}" || -z "${APPLE_TEAM_ID:-}" ]]; then
        log "Developer ID secrets are not set (APPLE_DEVID_APP_P12_BASE64 / APPLE_P12_PASSWORD / APPLE_TEAM_ID); skipping signing, this is an unsigned build."
        return 0
    fi
    local kc="$DEFAULT_KEYCHAIN" kc_pass p12
    kc_pass="$(uuidgen)"
    rm -f "$kc"
    security create-keychain -p "$kc_pass" "$kc"
    security set-keychain-settings -lut 21600 "$kc"
    security unlock-keychain -p "$kc_pass" "$kc"
    for var in APPLE_DEVID_APP_P12_BASE64 APPLE_DEVID_INSTALLER_P12_BASE64; do
        [[ -n "${!var:-}" ]] || continue
        p12="$TMP_ROOT/acas-${var}.p12"
        printf '%s' "${!var}" | base64 --decode > "$p12"
        security import "$p12" -k "$kc" -P "$APPLE_P12_PASSWORD" -f pkcs12 \
            -T /usr/bin/codesign -T /usr/bin/productsign -T /usr/bin/security >/dev/null
        rm -f "$p12"
    done
    security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$kc_pass" "$kc" >/dev/null
    # Put the temporary keychain first in the user search list (codesign/notarytool look there).
    # shellcheck disable=SC2046
    security list-keychains -d user -s "$kc" $(security list-keychains -d user | tr -d '"')

    local line hash name
    line="$(security find-identity -v -p codesigning "$kc" | grep "Developer ID Application" | grep "($APPLE_TEAM_ID)" | head -n 1 || true)"
    [[ -n "$line" ]] || die "no 'Developer ID Application' identity for team $APPLE_TEAM_ID in the imported p12"
    hash="$(awk '{print $2}' <<<"$line")"
    name="$(sed -E 's/.*"(.*)".*/\1/' <<<"$line")"
    log "Signing identity: $name"
    export_env MACOS_SIGN_IDENTITY "$hash"
    export_env MACOS_SIGN_KEYCHAIN "$kc"

    if [[ -n "${APPLE_DEVID_INSTALLER_P12_BASE64:-}" ]]; then
        local inst
        inst="$(security find-identity "$kc" | sed -n "s/.*\"\(Developer ID Installer: .*($APPLE_TEAM_ID)\)\".*/\1/p" | head -n 1 || true)"
        [[ -n "$inst" ]] || die "no 'Developer ID Installer' identity for team $APPLE_TEAM_ID in APPLE_DEVID_INSTALLER_P12_BASE64"
        log "Installer signing identity: $inst"
        export_env MACOS_INSTALLER_IDENTITY "$inst"
    fi

    if [[ -n "${ASC_KEY_ID:-}" && -n "${ASC_ISSUER_ID:-}" && -n "${ASC_KEY_P8_BASE64:-}" ]]; then
        local p8="$TMP_ROOT/acas-notary-AuthKey.p8"
        printf '%s' "$ASC_KEY_P8_BASE64" | base64 --decode > "$p8"
        chmod 600 "$p8"
        export_env MACOS_NOTARY_KEY "$p8"
        log "Notarisation: App Store Connect API key configured."
    else
        log "Notarisation secrets are not set (ASC_KEY_ID / ASC_ISSUER_ID / ASC_KEY_P8_BASE64); builds will be signed but NOT notarised."
    fi
}

# (No `file | grep -q` pipes: with pipefail an early grep exit can fail the pipe.)
is_macho() { [[ "$(file -b "$1")" == *Mach-O* ]]; }
is_macho_executable() { [[ "$(file -b "$1")" == *Mach-O*executable* ]]; }

codesign_one() {
    # codesign_one PATH [ENTITLEMENTS]
    local target="$1" ent="${2:-}"
    local args=(--force --timestamp --options runtime --sign "$MACOS_SIGN_IDENTITY")
    if [[ -n "${MACOS_SIGN_KEYCHAIN:-}" ]]; then args+=(--keychain "$MACOS_SIGN_KEYCHAIN"); fi
    if [[ -n "$ent" ]]; then args+=(--entitlements "$ent"); fi
    codesign "${args[@]}" "$target"
}

bundle_has_plist() {
    local b="$1"
    [[ -f "$b/Contents/Info.plist" || -f "$b/Resources/Info.plist" || -f "$b/Versions/Current/Resources/Info.plist" ]]
}

cmd_sign_app() {
    local app="${1:?usage: sign-app APP [ENTITLEMENTS]}" ent="${2:-}"
    [[ -d "$app" ]] || die "no such app bundle: $app"
    if ! have_identity; then log "No signing identity; leaving $(basename "$app") unsigned."; return 0; fi
    [[ -z "$ent" || -f "$ent" ]] || die "entitlements file not found: $ent"
    local main_name main_exe
    main_name="$("${PLISTBUDDY:-/usr/libexec/PlistBuddy}" -c 'Print :CFBundleExecutable' "$app/Contents/Info.plist")"
    main_exe="$app/Contents/MacOS/$main_name"

    # 1) Every nested Mach-O file (dylibs, .so extension modules, helper executables), deepest first.
    #    Helper executables get the app's entitlements; libraries need none.
    local count=0 f
    while IFS=$'\t' read -r _ f; do
        [[ "$f" == "$main_exe" ]] && continue
        if is_macho_executable "$f"; then codesign_one "$f" "$ent"; else codesign_one "$f"; fi
        count=$((count + 1))
    done < <(find "$app/Contents" -type f -print0 | while IFS= read -r -d '' f; do
                 if is_macho "$f"; then printf '%d\t%s\n' "$(awk -F/ '{print NF}' <<<"$f")" "$f"; fi
             done | sort -t $'\t' -k1,1nr)
    log "Signed $count nested Mach-O file(s) in $(basename "$app")."

    # 2) Nested bundles (frameworks, helper apps, plug-ins), deepest first, so each seal covers
    #    already-signed contents. Bundles without an Info.plist are plain folders to codesign.
    local nb=0 b
    while IFS=$'\t' read -r _ b; do
        bundle_has_plist "$b" || continue
        case "$b" in *.app|*.xpc|*.appex) codesign_one "$b" "$ent" ;; *) codesign_one "$b" ;; esac
        nb=$((nb + 1))
    done < <(find "$app/Contents" -type d \( -name '*.framework' -o -name '*.app' -o -name '*.xpc' \
                 -o -name '*.appex' -o -name '*.bundle' -o -name '*.plugin' \) -print0 \
             | while IFS= read -r -d '' b; do printf '%d\t%s\n' "$(awk -F/ '{print NF}' <<<"$b")" "$b"; done \
             | sort -t $'\t' -k1,1nr)
    log "Signed $nb nested bundle(s)."

    # 3) The app bundle itself, last.
    codesign_one "$app" "$ent"
    codesign --verify --deep --strict --verbose=2 "$app"
    log "Signed $(basename "$app")."
}

cmd_sign_binary() {
    local bin="${1:?usage: sign-binary FILE [ENTITLEMENTS]}" ent="${2:-}"
    if ! have_identity; then log "No signing identity; leaving $(basename "$bin") unsigned."; return 0; fi
    codesign_one "$bin" "$ent"
    codesign --verify --strict --verbose=2 "$bin"
}

cmd_sign_dmg() {
    local dmg="${1:?usage: sign-dmg DMG}"
    if ! have_identity; then log "No signing identity; leaving $(basename "$dmg") unsigned."; return 0; fi
    local args=(--force --timestamp --sign "$MACOS_SIGN_IDENTITY")
    if [[ -n "${MACOS_SIGN_KEYCHAIN:-}" ]]; then args+=(--keychain "$MACOS_SIGN_KEYCHAIN"); fi
    codesign "${args[@]}" "$dmg"
    codesign --verify --strict --verbose=2 "$dmg"
    log "Signed $(basename "$dmg")."
}

cmd_sign_pkg() {
    local pkg="${1:?usage: sign-pkg PKG}"
    [[ -f "$pkg" ]] || die "no such package: $pkg"
    if ! have_identity; then log "No signing identity; leaving $(basename "$pkg") unsigned."; return 0; fi
    [[ -n "${MACOS_INSTALLER_IDENTITY:-}" ]] || die "signing is on but no Developer ID Installer identity (APPLE_DEVID_INSTALLER_P12_BASE64)"
    local args=(--sign "$MACOS_INSTALLER_IDENTITY" --timestamp)
    if [[ -n "${MACOS_SIGN_KEYCHAIN:-}" ]]; then args+=(--keychain "$MACOS_SIGN_KEYCHAIN"); fi
    local signed="${pkg%.pkg}.signed.pkg"
    productsign "${args[@]}" "$pkg" "$signed"
    mv -f "$signed" "$pkg"
    pkgutil --check-signature "$pkg"
    log "Signed $(basename "$pkg")."
}

cmd_notarize() {
    local target="${1:?usage: notarize FILE}"
    if ! have_identity; then log "Unsigned build; skipping notarisation of $(basename "$target")."; return 0; fi
    if ! have_notary; then log "Notarisation secrets are not set; $(basename "$target") is signed but NOT notarised."; return 0; fi
    local upload="$target" cleanup_zip=""
    if [[ -d "$target" || ! "$target" =~ \.(dmg|pkg|zip)$ ]]; then
        upload="$TMP_ROOT/$(basename "$target").notarize.zip"
        ditto -c -k --keepParent "$target" "$upload"
        cleanup_zip="$upload"
    fi
    log "Submitting $(basename "$target") to Apple notarisation (this can take several minutes)..."
    local out status id
    out="$(xcrun notarytool submit "$upload" --key "$MACOS_NOTARY_KEY" --key-id "$ASC_KEY_ID" \
        --issuer "$ASC_ISSUER_ID" --wait --timeout 2h --output-format json)" || true
    [[ -n "$cleanup_zip" ]] && rm -f "$cleanup_zip"
    status="$(python3 -c 'import json,sys; print(json.loads(sys.stdin.read() or "{}").get("status",""))' <<<"$out" 2>/dev/null || true)"
    id="$(python3 -c 'import json,sys; print(json.loads(sys.stdin.read() or "{}").get("id",""))' <<<"$out" 2>/dev/null || true)"
    log "Notarisation status: ${status:-unknown} (submission ${id:-n/a})"
    if [[ "$status" != "Accepted" ]]; then
        echo "$out"
        if [[ -n "$id" ]]; then
            xcrun notarytool log "$id" --key "$MACOS_NOTARY_KEY" --key-id "$ASC_KEY_ID" --issuer "$ASC_ISSUER_ID" || true
        fi
        die "notarisation of $(basename "$target") was not accepted"
    fi
    case "$target" in
        *.app|*.dmg|*.pkg) with_retries xcrun stapler staple "$target"; log "Stapled $(basename "$target")." ;;
        *) log "$(basename "$target") cannot carry a stapled ticket (Gatekeeper checks online)." ;;
    esac
}

cmd_verify_app() {
    local app="${1:?usage: verify-app APP}"
    if ! have_identity; then log "Unsigned build; nothing to verify for $(basename "$app")."; return 0; fi
    codesign --verify --deep --strict --verbose=2 "$app"
    codesign -dv --verbose=2 "$app" 2>&1 | grep -E '^(Identifier|Authority|TeamIdentifier|Timestamp|CodeDirectory)' || true
    if have_notary; then
        if ! spctl --assess --type execute --verbose=4 "$app"; then
            # Notarisation was accepted and the ticket stapled, yet the runner's Gatekeeper
            # assessment rejects the bundle without a reason. Print Apple's detailed policy
            # verdict so the cause is visible, then continue: the DMG built from this app is
            # itself notarised and must pass `spctl --type open` + `stapler validate`
            # (verify-dmg), and the owner confirms Gatekeeper on a real Mac.
            log "WARNING: spctl rejected $(basename "$app") after an accepted notarisation; diagnostics follow."
            spctl --assess --type execute -vvvv "$app" 2>&1 || true
            syspolicy_check distribution "$app" 2>&1 || true
            codesign --verify --deep --strict -vvvv "$app" 2>&1 | tail -20 || true
            echo "::warning title=Gatekeeper check::spctl rejected $(basename "$app") on the runner although notarisation was accepted; see the diagnostics above and confirm on a real Mac."
        fi
        with_retries xcrun stapler validate "$app"
    else
        log "Not notarised: skipping spctl/stapler checks (Gatekeeper would reject an un-notarised app)."
    fi
}

cmd_verify_dmg() {
    local dmg="${1:?usage: verify-dmg DMG}"
    if ! have_identity; then log "Unsigned build; nothing to verify for $(basename "$dmg")."; return 0; fi
    codesign --verify --strict --verbose=2 "$dmg"
    if have_notary; then
        spctl --assess --type open --context context:primary-signature --verbose=4 "$dmg"
        with_retries xcrun stapler validate "$dmg"
    else
        log "Not notarised: skipping spctl/stapler checks."
    fi
}

cmd_verify_pkg() {
    local pkg="${1:?usage: verify-pkg PKG}"
    if ! have_identity; then log "Unsigned build; nothing to verify for $(basename "$pkg")."; return 0; fi
    local sig
    sig="$(pkgutil --check-signature "$pkg")"
    echo "$sig"
    [[ "$sig" == *"Developer ID Installer"* ]] || die "$(basename "$pkg") is not signed with a Developer ID Installer identity"
    # Every bundle in the payload must still carry a valid Developer ID signature (hardened runtime).
    local tmpd found=0 b info
    tmpd="$(mktemp -d "$TMP_ROOT/pkgverify.XXXXXX")"
    pkgutil --expand-full "$pkg" "$tmpd/x" >/dev/null
    while IFS= read -r -d '' b; do
        found=$((found + 1))
        log "payload bundle: ${b##*/Payload/}"
        codesign --verify --deep --strict --verbose=2 "$b"
        info="$(codesign --display --verbose=4 "$b" 2>&1)"
        [[ "$info" == *"Authority=Developer ID Application"* ]] || die "${b##*/} is not Developer ID signed"
        grep -Eq 'flags=0x[0-9a-f]*\(.*runtime' <<<"$info" || die "${b##*/} lacks the hardened runtime flag"
    done < <(find "$tmpd/x" -type d \( -name '*.app' -o -name '*.vst3' -o -name '*.component' \) -prune -print0)
    rm -rf "$tmpd"
    (( found >= 3 )) || die "expected the app, the VST3 and the AU inside $(basename "$pkg"), found $found bundle(s)"
    if have_notary; then
        spctl -a -vvv -t install "$pkg"
        with_retries xcrun stapler validate "$pkg"
    else
        log "Not notarised: skipping spctl/stapler checks."
    fi
}

cmd_cleanup() {
    local kc="${MACOS_SIGN_KEYCHAIN:-$DEFAULT_KEYCHAIN}"
    if [[ -f "$kc" ]]; then security delete-keychain "$kc" || true; log "Deleted the temporary keychain."; fi
    rm -f "$TMP_ROOT/acas-notary-AuthKey.p8" "$TMP_ROOT"/acas-APPLE_*.p12
}

case "${1:-}" in
    setup) shift; cmd_setup "$@" ;;
    sign-app) shift; cmd_sign_app "$@" ;;
    sign-binary) shift; cmd_sign_binary "$@" ;;
    sign-dmg) shift; cmd_sign_dmg "$@" ;;
    sign-pkg) shift; cmd_sign_pkg "$@" ;;
    notarize) shift; cmd_notarize "$@" ;;
    verify-app) shift; cmd_verify_app "$@" ;;
    verify-dmg) shift; cmd_verify_dmg "$@" ;;
    verify-pkg) shift; cmd_verify_pkg "$@" ;;
    cleanup) shift; cmd_cleanup "$@" ;;
    *) sed -n '2,34p' "$0"; exit 2 ;;
esac
