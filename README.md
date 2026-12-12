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
confirmations every 30 minutes while open. Packaging (signed installers via CI, like SURFACE) is
the next step and not done yet.

## Plugin: "Stamp this bounce" (VST3 / AU, beta)
Put **Sonic DNA** on your master bus. Press **Arm**, play the song from the top, then press
**Stamp this bounce**: the audio that played (passed through untouched, zero latency) is saved as a
32-bit float WAV in `Documents/Sonic DNA/Bounces/` and stamped, with the receipt + `.ots` next to it.
**Stamp a file...** stamps a bounce you exported from the DAW. Only a 32-byte fingerprint leaves the
computer. Add the receipt to the desktop app (or run `sonicdna upgrade`) to follow the Bitcoin confirmation.

Build (never for release; CI builds the release zips):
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
