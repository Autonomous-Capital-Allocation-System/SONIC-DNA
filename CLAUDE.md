# SONIC-DNA

<!-- CURRENT-STATE -->
## ▶ CURRENT STATE (updated 2026-12-12, check before starting work)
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
- Installers are built by CI only, never locally (same routine as SURFACE). Not set up yet.
- Spec, roadmap and open owner questions: `docs/SPEC.md`.
- `plugin/` = JUCE 8.0.15 VST3/AU ("Stamp this bounce"). Build only under `E:\build\sonicdna-plugin`
  with `-- -m:1 -p:CL_MPCount=2`. Its receipts must stay byte-compatible with the engine: after any
  engine format change run `plugin/tests/make_vectors.py`, rebuild, rerun `sonicdna_plugin_tests`.
  Version lives in `sonicdna.py`, `scripts/installer_windows.iss` and `plugin/CMakeLists.txt` (tested).

## Discord build loop
This repo posts to **#software** (Discord build loop; kit rules imported below).
@C:/ACAS_Exchange/BuildLoop/CLAUDE.md
