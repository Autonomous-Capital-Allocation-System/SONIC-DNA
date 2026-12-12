# SONIC-DNA

<!-- CURRENT-STATE -->
## ▶ CURRENT STATE (updated 2026-12-12, check before starting work)
- **0.2.0-beta.2 = one installer per platform (app + plugin). CI DONE 2026-12-12: SUCCESS run 48969281172 @ c1922cd** (Win installer + VST3 Authenticode Valid, Defender clean; Mac pkg Developer ID Installer, notarised Accepted, stapled, spctl source=Notarized Developer ID, contains app + VST3 + AU); prerelease v0.2.0-beta.2 created; repo PRIVATE; test copies `Quietwire/ACAS-Test-Builds/New-Plugins/_GENESIS-BUILDS-2026-12-12/SonicDNA-beta.2/`. OWNER TEST PASSED 2026-12-12 on Mac: pkg installs app + VST3 + AU, plugin stamps in Ableton, app opens with no warning, add receipt, confirmations (block 979792), verify, new stamp, Founders gold all OK. FUNCTIONALLY DONE. NEXT: owner design review (UI, logo) before v1.0.0; no public release until then. Owner feedback: beta.1 shipped the app installer plus separate plugin zips to copy by hand. Now Windows `SonicDNA_Windows_<ver>_Setup.exe` (Inno, admin) installs the app to Program Files and the signed `Sonic DNA.vst3` to Common Files\VST3 (silently removes a per-user beta.1 install); macOS `SonicDNA_Mac_<ver>.pkg` (productsigned Developer ID Installer, notarised + stapled) installs SonicDNA.app to /Applications (only on macOS 15+ Apple silicon) and VST3 + AU to /Library/Audio/Plug-Ins. The DMG and the plugin zips are gone; the release gets only the two installers + .sha256. App/plugin code unchanged. Dispatch: version `0.2.0-beta.2`.
- **0.2.0-beta.1 built and committed** (317ea2a on `master`): new VST3/AU plugin 'Stamp this bounce' + Founders gold in the app. Local tests + pluginval passed 2026-12-11.
- **CI build DONE 2026-12-12: SUCCESS**, run 48947612504 @ 2680ad1 (first run 48946171043 failed: juce::ssize_t on Mac, fixed in 2680ad1); GitHub prerelease v0.2.0-beta.1 created by CI; repo verified PRIVATE; Windows installer Defender-clean. Artifacts: `E:/build/ci-artifacts/SONIC-DNA/<run>/`; owner test copies in `Quietwire/ACAS-Test-Builds/New-Plugins/_GENESIS-BUILDS-2026-12-12/`.
- OWNER TEST PASSED 2026-12-12 (Mac record+stamp, receipt verified by the Python engine; Founders gold). Signing secrets added by owner 2026-12-12; SIGNED rebuild run 48964880517 (Win Authenticode Valid, Mac app + plugin notarised Accepted), prerelease v0.2.0-beta.1 assets replaced. Next: owner reinstalls signed Mac build (no Terminal step), then decide public release. NOT done yet: update feed (published LAST, separate owner yes).
- Do not start a new version on this repo without reading this block; update it when the state changes.


Sonic DNA lite: Bitcoin-timestamped proof of creation for musicians (OpenTimestamps).
`sonicdna.py` = engine + CLI (reference implementation); `sonicdna_app.py` + `desktop/` = PySide6 app.

## Rules
- Audio and file contents never leave the machine; only a nonce-wrapped 32-byte digest goes to the calendars.
- Never claim it proves authorship or copyright: it proves the files existed no later than a Bitcoin block's time.
- Use the `opentimestamps` library directly. The official `ots` CLI crashes on Windows (OpenSSL lookup).
- Calendar upgrade URIs stay whitelisted (`TRUSTED_CALENDAR_HOST_SUFFIXES`).
- `.venv\Scripts\python -m pytest -q` before every commit. Tests must stay offline (fake calendar).
- Installers are built by CI only, never locally (same routine as SURFACE: public -> dispatch -> private).
- Packaging = ONE installer per platform, app + plugin together (like every ACAS product; never ship
  plugin zips again). `.github/workflows/build.yml`: `plugin_windows` / `plugin_macos` build, test,
  pluginval and sign the plugin, then hand the bundles to the `windows` / `macos` jobs as 1-day
  `plugin-bundle-*` artifacts. Windows: `scripts/installer_windows.iss` (`/DPluginDir`, admin install,
  VST3 into `{commoncf64}\VST3`). macOS: `scripts/make_pkg.sh` + `packaging/macos/` (distribution.xml,
  pre/postinstall scripts) -> `macos_sign.sh sign-pkg` / `notarize` / `verify-pkg`.
  `iscc` lives at `%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe` for a local syntax check only.
- Spec, roadmap and open owner questions: `docs/SPEC.md`.
- `plugin/` = JUCE 8.0.15 VST3/AU ("Stamp this bounce"). Build only under `E:\build\sonicdna-plugin`
  with `-- -m:1 -p:CL_MPCount=2`. Its receipts must stay byte-compatible with the engine: after any
  engine format change run `plugin/tests/make_vectors.py`, rebuild, rerun `sonicdna_plugin_tests`.
  Version lives in `sonicdna.py`, `scripts/installer_windows.iss` and `plugin/CMakeLists.txt` (tested).

## Discord build loop
This repo posts to **#software** (Discord build loop; kit rules imported below).
@C:/ACAS_Exchange/BuildLoop/CLAUDE.md
