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
Tests use a fake calendar, so they never touch the network.

`demo/` holds a generated demo song and its real, live stamp (2026-12-10).
