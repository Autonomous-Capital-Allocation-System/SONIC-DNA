# Sonic DNA lite

Bitcoin-timestamped proof that your music existed. Free, private (audio never leaves your
machine), and verifiable by anyone with standard OpenTimestamps tools. Spec: `docs/SPEC.md`.

## Setup (once)
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Use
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
