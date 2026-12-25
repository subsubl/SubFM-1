# TWOOP

Two-operator FM, eight voices — a crisp, playable FM synth on the M-VAVE FM-1,
built on SubCore ([fm-1-subcore](https://github.com/subsubl/fm-1-subcore),
pinned tag `subcore-v0.3.1`). `v0.5` upgrades TWOOP to a **3-view flicker-free
canvas GUI** with a live twin-operator FM oscilloscope, ADSR envelope curve,
8-voice metering, keyboard strip, 270° rotary dials, and 4 instant patches.

Package identity family: **FM-1_65x** (dev `FM-1_650`; releases 0.1..0.9 map to
`FM-1_651`..`FM-1_659`) — claimed in [`docs/IDENTITIES.md`](../../docs/IDENTITIES.md)
after the scripted collision check against the live Firmware Hub catalog. `v0.5`
ships as `FM-1_655`.

## Screens

| FM Scope | Envelope | Keys |
| :---: | :---: | :---: |
| ![FM Scope](docs/screens/01-hero-scope.png) | ![Envelope](docs/screens/02-envelope.png) | ![Keys](docs/screens/03-keys.png) |

## Controls

| Control | Action |
| --- | --- |
| KEYS | Twelve white keys play C major (MIDI 36 + octave shift), 8-voice round-robin polyphony |
| KNOB 1 | Operator ratio: 0.25x, 0.5x, 1.0x, 1.5x, 2.0x |
| KNOB 2 | FM depth: 0–100% (0.03–0.25 cycle modulator swing) |
| KNOB 3 | Decay / sustain: 3.0 s down to 0.3 s, plus matching sustain floor |
| KNOB 4 | Level: 0–100% (with odd-symmetric cubic soft-limiting on chords) |
| SELECT / SEL | Cycle views: FM Scope, Envelope, Keys |
| ALGORITHM | Step operator ratio cleanly across 0.25x–2.0x |
| PRESETS | Cycle 4 instant patches: `INIT`, `BELL`, `BASS`, `GLASS` |
| OCT− / OCT+ | Shift keyboard octave (−1 to +1) |
| HOME | Smooth 4 s fade-out to silence; any key starts playing again |
| MASTER | Platform master volume |

Nothing is kept between power-offs; every start loads `INIT` at gentle defaults
(`KNOB 4` at 100/127). Integer-only engine (no float/double, no 64-bit division,
raw Q15 output contract).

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