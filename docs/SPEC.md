# Sonic DNA lite: one-page spec (v0.1, 2026-12-10)

## What it is
A free ACAS tool that gives musicians independent, tamper-evident proof that a specific
version of their work (a track, stem, sample, preset or whole project folder) existed
no later than a given date. The date comes from the Bitcoin blockchain, so it does not
depend on trusting ACAS.

## Who it's for / the problem
Producers, songwriters and sound designers who worry about stolen samples, leaked
demos, AI copies and "who made it first" disputes between collaborators.

## How it works
1. **Hash locally.** Every file is hashed (SHA-256) on the user's machine. Audio never leaves it.
2. **Receipt.** The hashes, file names, sizes and an optional label go into a small receipt file
   (`<name>__<time>.sonicdna.json`). The user keeps it.
3. **Anchor.** The receipt's SHA-256, wrapped with a random 16-byte nonce, goes to the four public
   OpenTimestamps calendars. They batch it into a Bitcoin transaction (usually within 1-6 hours).
   Only 32 random-looking bytes leave the machine.
4. **Proof.** The calendars' answer is saved as `<receipt>.ots`. `upgrade` later fetches the final
   Bitcoin part of the proof.
5. **Verify.** Checks that (a) the proof belongs to this exact receipt, (b) the files still match it,
   and (c) the proof's Bitcoin block is real, cross-checked on two independent block explorers
   (blockstream.info, mempool.space). No Bitcoin node needed.

Each new stamp of the same project is a new dated record, building the creative history
(idea, production, mixdown, master) described in the original concept.

## What it proves, and what it does NOT
- **Proves:** these exact bytes existed no later than the Bitcoin block's time.
- **Does not prove:** who made it, or copyright ownership. Someone else could stamp the same file.
  It is supporting evidence of chronology, alongside registration with a copyright office or PRO.
- `created_utc` in the receipt is self-reported. Only the Bitcoin time counts.
- Re-encoding, bouncing again or even re-saving a file changes its hash. Users should stamp the
  exact files they deliver or archive.

## Interoperability
The `.ots` file is a standard OpenTimestamps proof of the receipt JSON. Anyone can verify it with
any OpenTimestamps tool (for example opentimestamps.org) without ACAS software. If ACAS disappears,
the proofs still work.

## Cost and risk
- Free: the public calendars pay the Bitcoin fees. No token, no wallet, no account.
- Legal: no securities or money questions. Marketing must not say "copyright protection".

## Roadmap
1. **v0.1 command-line prototype** (this repo): stamp, upgrade, verify. DONE.
2. **Desktop app:** drag a file or folder in, get the receipt; shows a "pending/confirmed" history list
   per project; checks for upgrades automatically. PySide6, same shell style as SURFACE.
   v0.1 runs from source (DONE 2026-12-10). Next: Windows + Mac installers through CI and the
   ACAS signing pipeline, licensing/update feed only if it becomes paid.
3. **Plugin (VST3/AU, JUCE):** a "Stamp this bounce" button. Port the logic to C++ (SHA-256 + a small
   .ots writer + HTTPS to the calendars). Python stays the reference implementation and test oracle.
   STARTED 2026-12-11 (0.2.0-beta.1, `plugin/`): zero-latency, bit-exact pass-through effect. "Arm"
   records what plays through it (lock-free FIFO to a writer thread) to a 32-bit float WAV in
   `Documents/Sonic DNA/Bounces/<label>-<YYYYMMDD-HHMMSS>.wav`; "Stamp this bounce" finishes the file
   and stamps it; "Stamp a file..." stamps an exported bounce. Receipts and proofs are byte-for-byte
   the engine's format (checked against Python-generated vectors and by verifying C++ stamps with the
   Python engine). Since 0.2.0-beta.2 the plugin ships INSIDE the one installer per platform (Windows
   Setup.exe: VST3 into Common Files\VST3; macOS .pkg: VST3 + AU universal into /Library/Audio/Plug-Ins),
   signed with the app. Next: letting the app pick up plugin receipts by itself.
4. **Optional paid tier later:** a hosted vault for receipts, PDF certificates, team/collaborator
   records, and an ACAS-run calendar. This is where ACAS tokens/credits could plug in, if ever.

## Open questions for the owner and Justin
- Name: "Sonic DNA" as the product name? Trademark check needed before a public launch.
- Should the receipt hide file names by default (privacy) and only store hashes?
- Free forever as a marketing funnel, or freemium from day one?
