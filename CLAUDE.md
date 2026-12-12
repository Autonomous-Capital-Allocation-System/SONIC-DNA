# SONIC-DNA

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
