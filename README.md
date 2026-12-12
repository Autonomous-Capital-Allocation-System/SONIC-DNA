# Sonic DNA lite

Bitcoin-timestamped proof that your music existed. Free, private (audio never leaves your
machine), and verifiable by anyone with standard OpenTimestamps tools. Spec: `docs/SPEC.md`.

## Setup (once)
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Desktop app
Double-click `Sonic DNA.cmd` (or `.venv\Scripts\python sonicdna_app.py`). Drop a file or project
folder on the window; the receipt + proof are saved next to it. The app remembers your stamps
(`%APPDATA%\ACAS Tools\Sonic DNA\history.json`, a list of pointers only) and checks for Bitcoin
confirmations every 30 minutes while open.

## Install: one installer per platform (app + plugin)
- **Windows:** run `SonicDNA_Windows_<version>_Setup.exe`. It installs the app (`C:\Program Files\Sonic DNA`)
  and the plugin `Sonic DNA.vst3` into `C:\Program Files\Common Files\VST3`. Uninstalling removes both.
- **macOS:** double-click `SonicDNA_Mac_<version>.pkg`. It installs `SonicDNA.app` into Applications
  (macOS 15+, Apple silicon) and the plugin as VST3 + AU (universal, macOS 11+) into
  `/Library/Audio/Plug-Ins/VST3` and `/Library/Audio/Plug-Ins/Components`.

Nothing to copy by hand. Quit your DAW before installing; rescan plug-ins if it does not show up.
Installers are built, signed and notarised by CI only (`.github/workflows/build.yml`).

## Plugin: "Stamp this bounce" (VST3 / AU, beta)
Put **Sonic DNA** on your master bus. Press **Arm**, play the song from the top, then press
**Stamp this bounce**: the audio that played (passed through untouched, zero latency) is saved as a
32-bit float WAV in `Documents/Sonic DNA/Bounces/` and stamped, with the receipt + `.ots` next to it.
**Stamp a file...** stamps a bounce you exported from the DAW. Only a 32-byte fingerprint leaves the
computer. Add the receipt to the desktop app (or run `sonicdna upgrade`) to follow the Bitcoin confirmation.

Build for development only (CI builds the plugin into the release installers):
```
cmake -S plugin -B E:\build\sonicdna-plugin
cmake --build E:\build\sonicdna-plugin --config Release --target SonicDnaPlugin_VST3 sonicdna_plugin_tests sonicdna_stamp -- -m:1 -p:CL_MPCount=2
E:\build\sonicdna-plugin\sonicdna_plugin_tests_artefacts\Release\sonicdna_plugin_tests.exe
```
`plugin/tests/make_vectors.py` regenerates the C++ test vectors from the Python engine.

## Founders
ACAS Founders load their `.acasperk` pass once; it is kept in the shared ACAS folder
(`%APPDATA%\ACAS Tools\Founders\` on Windows, `~/Library/Application Support/ACAS Tools/Founders/` on Mac)
so every ACAS product sees it. Click the badge for the Founders lounge and the "Founders gold" look.

## Command line
```
sonicdna stamp "C:\Music\My Song" --label "mixdown v3"   # file or whole folder
sonicdna upgrade "<receipt>.sonicdna.json"               # a few hours later: fetch Bitcoin confirmation
sonicdna verify  "<receipt>.sonicdna.json"               # check files + Bitcoin anchor
```
(`sonicdna.cmd` runs the tool from the venv on Windows.)

## Tests
```
.venv\Scripts\python -m pytest -q
```
Tests use a fake calendar, so they never touch the network. `tests/test_plugin_compat.py` also stamps a
WAV with the plugin's C++ stamper when it is built (`SONICDNA_PLUGIN_CLI`), and against the live
calendars only with `SONICDNA_LIVE=1`.

`demo/` holds a generated demo song and its real, live stamp (2026-12-10).
