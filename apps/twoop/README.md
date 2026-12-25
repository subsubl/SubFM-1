# TWOOP

Two-operator FM, eight voices — a crisp, playable FM synth on the M-VAVE FM-1,
built on SubCore ([fm-1-subcore](https://github.com/subsubl/fm-1-subcore),
pinned tag `subcore-v0.3.1`). `v0.6` unlocks all **27 piano keys** (F3–G5),
all 14 FM-1 buttons, a **32-step phrase recorder**, arpeggiator, Hold/Latch,
5.5 Hz vibrato LFO, stereo chorus, scale snap, flash save, and TIMER4 idle-skipping.

Package identity family: **FM-1_65x** (dev `FM-1_650`; releases 0.1..0.9 map to
`FM-1_651`..`FM-1_659`) — claimed in [`docs/IDENTITIES.md`](../../docs/IDENTITIES.md)
after the scripted collision check against the live Firmware Hub catalog. `v0.6`
ships as `FM-1_656`.

## Screens

| FM Scope | Envelope | Keys |
| :---: | :---: | :---: |
| ![FM Scope](docs/screens/01-hero-scope.png) | ![Envelope](docs/screens/02-envelope.png) | ![Keys](docs/screens/03-keys.png) |

## Controls

| Control | Action |
| --- | --- |
| KEYS (all 27) | F3–G5 chromatic or scale-snapped, 8-voice polyphony |
| KNOB 1 | Operator ratio: 0.25x, 0.5x, 1.0x, 1.5x, 2.0x |
| KNOB 2 | FM depth: 0–100% (0.03–0.25 cycle modulator swing) |
| KNOB 3 | Decay / sustain: 3.0 s down to 0.3 s, plus matching sustain floor |
| KNOB 4 | Level: 0–100% (with odd-symmetric cubic soft-limiting on chords) |
| SELECT / SEL | Cycle views: FM Scope, Envelope, Keys |
| ALGORITHM | Step operator ratio cleanly across 0.25x–2.0x |
| PRESETS | Cycle 4 instant patches: `INIT`, `BELL`, `BASS`, `GLASS` |
| OCT− / OCT+ | Shift keyboard octave (−2 to +2) |
| HOME | Smooth 4 s fade-out to silence and stop arp/loop |
| ENV | Jump to Envelope / Voices view |
| LFO | Toggle 5.5 Hz pitch vibrato |
| FX | Toggle stereo chorus |
| ARP | Toggle 16th-note arpeggiator |
| SEQ | Toggle key Hold / Latch |
| REC | Cycle 32-step phrase recorder (`REC` → `LOOP` → `OFF`) |
| PLAY | Play / pause arp & phrase loop |
| EDIT | Clear phrase loop (or jump to Keys view) |
| GLO | Cycle scale snap (`CHROMATIC` / `C MAJOR` / `PENT MIN`) |
| SAVE | Save patch & settings to flash |
| MASTER | Platform master volume |

## Screen

![TWOOP screen render](screen.png)

Host-rendered by `tools/build_app.py twoop --host-tests` using
`scripts/hello.txt` (plays a 4-note C-major chord across all three views).

## Build & install

    python3 -m unittest -v apps/twoop/tests/test_twoop.py
    python3 tools/build_app.py twoop                 # dev  -> build/twoop.fwsc
    python3 tools/build_app.py twoop --release 0.5   # rel  -> build/twoop-0.5.fwsc (FM-1_655)
    python3 tools/build_app.py twoop --host-tests    # + WAV & screen PNGs, no hardware

Install via the SubFM-1 web flasher (Chrome/Edge desktop) or the vendored
desktop installer `tools/fm1_install.py`. **Back up your device first**
([`docs/RESCUE.md`](../../docs/RESCUE.md)); verify the SHA-256 against the
catalog before flashing.

## Status & licensing

`channel: beta` — host-render-tested in CI; **not yet bench-verified on real
hardware**. GPL-3.0-only, built on SubCore, inheriting the Felucca → SLOOP →
Dinghy lineage; full credits in [`LICENSING.md`](../../LICENSING.md) and the
`credits` field of `app.json`. Logo: TWOOP's own mark (two operators, two
circles).

TWOOP is not made or endorsed by M-VAVE. "M-VAVE", "FM-1" are their marks.